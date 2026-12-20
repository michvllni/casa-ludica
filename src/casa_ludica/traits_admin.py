"""Admin: edit the trait list (features and levels) and clean up tags."""

import json
import re
import sqlite3
import unicodedata

from fastapi import APIRouter, Depends, Request, Response
from starlette.datastructures import FormData

from casa_ludica import games
from casa_ludica.admin import RowId, _require_admin, _tag_names
from casa_ludica.ranking import COMPLEXITY
from casa_ludica.web import Database, Form, redirect, render, text

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])

TEXT_FIELDS = {"name_de": 40, "name_en": 40, "description_de": 200, "description_en": 200}
KINDS = ("feature", "level")
# The lobby's complexity limit needs this one
KEPT = {COMPLEXITY}
NEIGHBOUR_ABOVE = (
    "SELECT id, position FROM traits WHERE kind = ? AND position < ? ORDER BY position DESC LIMIT 1"
)
NEIGHBOUR_BELOW = (
    "SELECT id, position FROM traits WHERE kind = ? AND position > ? ORDER BY position LIMIT 1"
)


def _usable(value: str, longest: int, *, required: bool) -> bool:
    return (bool(value) or not required) and len(value) <= longest and value.isprintable()


def _slug(database: sqlite3.Connection, name: str) -> str:
    """A unique slug from the English name, for example "Worker placement" -> "worker-placement"."""
    plain = unicodedata.normalize("NFKD", name.casefold()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "trait"
    slug, number = base, 1
    while database.execute("SELECT 1 FROM traits WHERE slug = ?", (slug,)).fetchone():
        number += 1
        slug = f"{base}-{number}"
    return slug


def _find(database: sqlite3.Connection, trait_id: int) -> sqlite3.Row | None:
    return database.execute("SELECT * FROM traits WHERE id = ?", (trait_id,)).fetchone()


def _linked_tags(database: sqlite3.Connection, trait_id: int) -> set[int]:
    rows = database.execute("SELECT tag_id FROM feature_tags WHERE trait_id = ?", (trait_id,))
    return {row["tag_id"] for row in rows}


@router.get("/traits")
def list_traits(request: Request, database: Database) -> Response:
    traits = games.all_traits(database)
    return render(
        request,
        "admin/traits.html",
        features=[t for t in traits if t["kind"] == "feature"],
        levels=[t for t in traits if t["kind"] == "level"],
    )


def _form(
    request: Request,
    database: sqlite3.Connection,
    trait: sqlite3.Row | None,
    kind: str,
    values: dict[str, str],
    chosen: set[int],
    **context: object,
) -> Response:
    context = {"new_tags": "", **context}
    return render(
        request,
        "admin/trait.html",
        trait=trait,
        kind=kind,
        values=values,
        tags=games.all_tags(database),
        chosen=chosen,
        **context,
    )


@router.get("/traits/new")
def new_trait(request: Request, database: Database, kind: str = "feature") -> Response:
    kind = kind if kind in KINDS else "feature"
    return _form(request, database, None, kind, dict.fromkeys(TEXT_FIELDS, ""), set())


@router.get("/traits/{trait_id}")
def edit_trait(request: Request, database: Database, trait_id: RowId) -> Response:
    trait = _find(database, trait_id)
    if not trait:
        return redirect("/admin/traits")
    values = {field: trait[field] for field in TEXT_FIELDS}
    return _form(request, database, trait, trait["kind"], values, _linked_tags(database, trait_id))


@router.post("/traits")
def create_trait(request: Request, database: Database, form: Form) -> Response:
    kind = text(form, "kind")
    return _save(request, database, form, None, kind if kind in KINDS else "feature")


@router.post("/traits/{trait_id}")
def update_trait(request: Request, database: Database, form: Form, trait_id: RowId) -> Response:
    trait = _find(database, trait_id)
    if not trait:
        return redirect("/admin/traits")
    return _save(request, database, form, trait, trait["kind"])


def _save(
    request: Request,
    database: sqlite3.Connection,
    form: FormData,
    trait: sqlite3.Row | None,
    kind: str,
) -> Response:
    values = {field: " ".join(text(form, field).split()) for field in TEXT_FIELDS}
    chosen = {
        int(v) for v in form.getlist("tag") if isinstance(v, str) and v.isdecimal() and len(v) < 19
    }
    typed = text(form, "new_tags")
    new_tags = _tag_names(typed) if kind == "feature" else ()

    def failed(error: str) -> Response:
        return _form(
            request, database, trait, kind, values, chosen, status=422, error=error, new_tags=typed
        )

    for field, longest in TEXT_FIELDS.items():
        if not _usable(values[field], longest, required=field.startswith("name")):
            return failed("error_trait_text")
    if new_tags is None:
        return failed("error_tags")
    # casefold in Python: SQLite's lower() leaves Ä, Ö and Ü alone
    same_name = any(
        row["name_de"].casefold() == values["name_de"].casefold()
        or row["name_en"].casefold() == values["name_en"].casefold()
        for row in database.execute(
            "SELECT name_de, name_en FROM traits WHERE id IS NOT ?", (trait and trait["id"],)
        )
    )
    if same_name:
        return failed("error_trait_exists")
    with database:
        database.execute("BEGIN IMMEDIATE")
        if trait is None:
            position = database.execute("SELECT coalesce(max(position), 0) + 1 FROM traits")
            trait_id = database.execute(
                "INSERT INTO traits (slug, kind, position, name_de, name_en, description_de,"
                " description_en) VALUES (:slug, :kind, :position, :name_de, :name_en,"
                " :description_de, :description_en)",
                {
                    **values,
                    "slug": _slug(database, values["name_en"]),
                    "kind": kind,
                    "position": position.fetchone()[0],
                },
            ).lastrowid
        else:
            trait_id = trait["id"]
            database.execute(
                "UPDATE traits SET name_de = :name_de, name_en = :name_en,"
                " description_de = :description_de, description_en = :description_en"
                " WHERE id = :id",
                {**values, "id": trait_id},
            )
        if kind == "feature":
            database.executemany(
                "INSERT INTO tags (name, kind) VALUES (?, 'mechanic')"
                " ON CONFLICT (name) DO NOTHING",
                [(name,) for name in new_tags],
            )
            ids = chosen | {
                row["id"]
                for name in new_tags
                for row in database.execute("SELECT id FROM tags WHERE name = ?", (name,))
            }
            set_feature_tags(database, trait_id, ids)
    return redirect("/admin/traits?saved=1")


@router.post("/traits/{trait_id}/move")
def move_trait(database: Database, form: Form, trait_id: RowId) -> Response:
    """Swap places with the neighbour of the same kind, up or down."""
    trait = _find(database, trait_id)
    if not trait:
        return redirect("/admin/traits")
    up = text(form, "direction") == "up"
    with database:
        neighbour = database.execute(
            NEIGHBOUR_ABOVE if up else NEIGHBOUR_BELOW, (trait["kind"], trait["position"])
        ).fetchone()
        if neighbour:
            database.execute(
                "UPDATE traits SET position = CASE id WHEN ? THEN ? ELSE ? END WHERE id IN (?, ?)",
                (trait_id, neighbour["position"], trait["position"], trait_id, neighbour["id"]),
            )
    return redirect(f"/admin/traits#trait-{trait_id}")


def _usage(database: sqlite3.Connection, trait_id: int) -> dict[str, int]:
    count = lambda sql: database.execute(sql, (trait_id,)).fetchone()[0]  # noqa: E731
    return {
        "profiles": count(
            "SELECT count(DISTINCT profile_id) FROM ("
            " SELECT profile_id FROM preferences WHERE trait_id = ? AND choice != 0"
            " UNION ALL SELECT profile_id FROM level_preferences WHERE trait_id = ?1)"
        ),
        # A level rated 0 ("not at all") is a rating too; features have no rows here (D48)
        "games": count("SELECT count(*) FROM game_traits WHERE trait_id = ?"),
        # Features live on games through tags, which stay when the feature goes
        "tagged": count(
            "SELECT count(DISTINCT game_id) FROM game_tags"
            " JOIN feature_tags USING (tag_id) WHERE trait_id = ?"
        ),
    }


@router.get("/traits/{trait_id}/delete")
def confirm_delete_trait(request: Request, database: Database, trait_id: RowId) -> Response:
    trait = _find(database, trait_id)
    if not trait:
        return redirect("/admin/traits")
    return render(
        request,
        "admin/delete_trait.html",
        trait=trait,
        kept=trait["slug"] in KEPT,
        usage=_usage(database, trait_id),
    )


@router.post("/traits/{trait_id}/delete")
def delete_trait(database: Database, trait_id: RowId) -> Response:
    trait = _find(database, trait_id)
    if trait and trait["slug"] not in KEPT:
        with database:
            # Preferences, strengths and tag links go with it (ON DELETE CASCADE)
            database.execute("DELETE FROM traits WHERE id = ?", (trait_id,))
            games.drop_unused_tags(database)
    return redirect("/admin/traits")


@router.get("/tags")
def list_tags(request: Request, database: Database, saved: str = "") -> Response:
    tags = database.execute(
        "SELECT tags.*, (SELECT count(*) FROM game_tags WHERE tag_id = tags.id) AS games,"
        " (SELECT group_concat(name_de, ', ') FROM traits JOIN feature_tags"
        "  ON trait_id = traits.id WHERE tag_id = tags.id) AS features_de,"
        " (SELECT group_concat(name_en, ', ') FROM traits JOIN feature_tags"
        "  ON trait_id = traits.id WHERE tag_id = tags.id) AS features_en"
        " FROM tags ORDER BY name COLLATE NOCASE"
    ).fetchall()
    return render(request, "admin/tags.html", tags=tags, saved=saved)


@router.get("/tags/{tag_id}/delete")
def confirm_delete_tag(request: Request, database: Database, tag_id: RowId) -> Response:
    tag = database.execute(
        "SELECT tags.*, (SELECT count(*) FROM game_tags WHERE tag_id = tags.id) AS games"
        " FROM tags WHERE id = ?",
        (tag_id,),
    ).fetchone()
    if not tag:
        return redirect("/admin/tags")
    return render(request, "admin/delete_tag.html", tag=tag)


def set_feature_tags(
    database: sqlite3.Connection, trait_id: int, tag_ids: set[int], main: int | None = -1
) -> None:
    """The tags that give a game this feature. A kept tag keeps its main-tag mark, unless
    main names the main tag (None: no main tag). The caller commits."""
    database.execute(
        "DELETE FROM feature_tags WHERE trait_id = ?"
        " AND tag_id NOT IN (SELECT value FROM json_each(?))",
        (trait_id, json.dumps(sorted(tag_ids))),
    )
    database.executemany(
        "INSERT OR IGNORE INTO feature_tags (trait_id, tag_id) SELECT ?, id FROM tags WHERE id = ?",
        [(trait_id, tag_id) for tag_id in tag_ids],
    )
    if main != -1:
        database.execute(
            "UPDATE feature_tags SET is_primary = (tag_id IS ?) WHERE trait_id = ?",
            (main, trait_id),
        )
    games.drop_unused_tags(database)


def rename_or_merge(database: sqlite3.Connection, tag_id: int, name: str) -> int | None:
    """Renames a tag; renaming it to an existing tag merges the two. Gives the tag's id
    afterwards (the other one's after a merge), or None if there is no such tag."""
    with database:
        database.execute("BEGIN IMMEDIATE")
        if not database.execute("SELECT 1 FROM tags WHERE id = ?", (tag_id,)).fetchone():
            return None
        other = database.execute(
            "SELECT id FROM tags WHERE name = ? AND id <> ?", (name, tag_id)
        ).fetchone()
        if other:
            database.execute(
                "INSERT OR IGNORE INTO game_tags (game_id, tag_id)"
                " SELECT game_id, ? FROM game_tags WHERE tag_id = ?",
                (other["id"], tag_id),
            )
            # Keeps the main-tag mark if either tag had it
            database.execute(
                "INSERT INTO feature_tags (trait_id, tag_id, is_primary)"
                " SELECT trait_id, ?, is_primary FROM feature_tags WHERE tag_id = ? AND true"
                " ON CONFLICT (trait_id, tag_id)"
                " DO UPDATE SET is_primary = max(is_primary, excluded.is_primary)",
                (other["id"], tag_id),
            )
            database.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            return other["id"]
        database.execute("UPDATE tags SET name = ? WHERE id = ?", (name, tag_id))
    return tag_id


@router.post("/tags/{tag_id}")
def rename_tag(database: Database, form: Form, tag_id: RowId) -> Response:
    """Rename a tag; renaming it to an existing tag merges the two."""
    names = _tag_names(text(form, "name"))
    if not names or len(names) != 1:
        return redirect("/admin/tags?saved=error")
    result = rename_or_merge(database, tag_id, names[0])
    if result is None:
        return redirect("/admin/tags")
    return redirect(f"/admin/tags?saved={'renamed' if result == tag_id else 'merged'}")


@router.post("/tags/{tag_id}/delete")
def delete_tag(database: Database, tag_id: RowId) -> Response:
    with database:
        database.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    return redirect("/admin/tags?saved=deleted")
