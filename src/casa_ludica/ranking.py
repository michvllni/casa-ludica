"""Ranks games for a group. Pure functions, so the rules are easy to test and to explain.

Traits come in two kinds:
- Features (dice, cards ...) a game has or not, through tags named like BGG's mechanics and
  categories; a game with a feature has strength 5 in it. Players say "no thanks", don't care,
  like a feature (D105) or must have it (D130).
- Levels (complexity, luck ...) say how much of something a game has, 0 to 5. Players choose the
  level they prefer (1 to 5) or don't care. There is no "no thanks" for a level (D115): it ruled
  out nearly every game for someone who wanted, say, little complexity; 1 says that instead.

A player's match with a game (0 to 1):
- Levels: each preferred level counts once, fully when the game is at that level and nothing
  when it is 5 away. Levels the game wasn't rated for are skipped (D86). Little waiting only
  counts when the game has less than preferred (D118): nobody minds waiting even less.
  A player without preferred levels matches every game by half here (before the likes).
- Length: if the player has a longest liked length, it counts for a fifth of the match; shorter
  games count fully (D117). The slider's end (180+) means no limit.
- Features (D129): each liked feature the game has adds the same 0.1, up to three of them; a liked
  feature the game lacks costs nothing, so liking dice never lowers a card game. For a player
  who likes features, the rest of the match (levels, length and own ratings below) is scaled to
  0.7, so the match stays 0 to 1 and reaches 1 only with three liked features.
- Must haves (D130): a feature the player marked "Unbedingt" counts like a like when the game has
  it; each one the game lacks costs 0.1 of that player's match (never below 0). It only lowers
  that player's own match: unlike "no thanks", it never moves a game below the line.

Like a refused feature, a game with 4 or more above anyone's preferred level moves below the line
for the whole group (owner's decision D50), except for little waiting (D118).
Too little only lowers that player's own match.

"No thanks" (the owner's rule: such games move down for the whole group):
- A game that is clearly built around a disliked trait (strength 3 or more) comes after every
  game without such a trait, however much the others like it. It stays on the list.
- Every disliked feature costs the group score 0.2 at strength 5 (D129): twice what a liked one
  gains one player, and more next to a like in a group, since likes are averaged over the
  players. So games below the line are ordered by how much is disliked and liked as well.
  Each disliked feature counts once, however many players dislike it; different ones add up.
  A level far too high costs 0.75.

History (D61):
- A player's own ratings of a game (1 to 5 stars, averaged) make up 30% of their match with it.
- A game that someone in the group played in the last 14 days costs the group score up to 0.1,
  in proportion to how many of them played it, so recent games give way to others for a while.

BoardGameGeek (D81): a game the BGG community voted best for exactly the group's player count
(at least 10 votes) gains 0.05. BGG's "more than the box says" answer is left out, so counts that
need an expansion never gain. Games with much text in them, by BGG's language poll, are only
marked, since nobody knows which language the copy on the shelf is in.

The group score is the average match minus those costs, plus that gain. The page shows the
average match.
"""

from dataclasses import dataclass, field

LENGTH_SHARE = 0.2
NO_LENGTH_LIMIT = 180  # the length slider's end, meaning this long or longer: no limit (D117)
TOO_MUCH_PENALTY = 0.75  # cost of each level far above someone's preferred one
STRONG = 3  # from this strength on, a disliked trait moves the game behind all others
COMPLEXITY = "complexity"


LIKE = 0.1  # gain of each liked feature a game has (D129)
MOST_LIKES = 3  # liked features beyond this many add nothing more
MUST_MISSING = LIKE  # cost of each must-have feature a game lacks, in that player's match (D130)
NO_THANKS = 2 * LIKE  # cost of each refused feature a game has: twice a like (D129)
MORE_IS_FINE = frozenset({"fast"})  # levels where more than preferred never costs (D118)
FEATURE = 5.0  # strength of a feature a game has (through one of its tags)
LEVEL_GAP = 4  # this much more than someone's preferred level moves a game below the line
RATING_SHARE = 0.3  # how much a player's own rating of a game counts in their match
RECENT_PENALTY = 0.1  # cost of a game everyone in the group played recently
BEST_BONUS = 0.05  # gain of a game BGG's community voted best for the group's player count


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    likes: frozenset[str]  # liked feature slugs (D105), must haves included
    no_thanks: frozenset[str] = frozenset()
    preferred_minutes: int | None = None
    levels: dict[str, int] = field(default_factory=dict)  # slug -> 1 to 5 (D115)
    ratings: dict[int, float] = field(default_factory=dict)  # game id -> average stars, 1 to 5
    recent: frozenset[int] = frozenset()  # ids of games played lately
    age: int | None = None  # from the profile's date of birth, if given (D124)
    musts: frozenset[str] = frozenset()  # must-have feature slugs, also in likes (D130)


@dataclass(frozen=True)
class Game:
    id: int
    title: str
    min_players: int
    max_players: int
    min_minutes: int
    max_minutes: int
    min_age: int
    strengths: dict[str, float]  # trait slug -> 0 to 5
    expansions: tuple[Game, ...] = ()
    best_players: frozenset[int] = frozenset()  # from BGG's community poll, if linked
    text_heavy: bool = False  # much text in the game, by BGG's language poll


@dataclass(frozen=True)
class Limits:
    players: int
    max_minutes: int | None = None
    youngest: int | None = None
    max_complexity: float | None = None


@dataclass
class Suggestion:
    game: Game
    score: float
    matches: dict[int, float]  # player id -> match
    reasons: list[str]  # trait slugs the group likes most in this game
    disliked: list[tuple[int, str]]  # (player id, trait slug) for "no thanks" traits the game has
    strongly_disliked: bool  # has a refused feature, or is far off someone's preferred level
    too_much: list[tuple[int, str]] = field(default_factory=list)  # (player id, level slug)
    expansion: Game | None = None  # needed for this many players
    played_recently: list[int] = field(default_factory=list)  # player ids
    details: dict[str, float] = field(default_factory=dict)
    fits: bool = True  # within the limits; only False when rank() was asked to keep such games
    best_count: bool = False  # BGG's community voted it best for this many players


ADULT = 18  # from this age on, a player's age sets no limit: box ages stop below it (D124)


def youngest(players: list[Player], typed: int | None) -> int | None:
    """The age limit: the one typed in, else the youngest player's age from their date of
    birth (D124). Players without one don't count; no limit when nobody has one or everybody
    is an adult."""
    if typed is not None:
        return typed
    ages = [player.age for player in players if player.age is not None]
    return min(ages) if ages and min(ages) < ADULT else None


def _length_fit(longest: int, game: Game) -> float:
    """1 up to the player's longest liked length, falling off the longer the game takes (D117).

    Short games are often played several times in a row, so they never lose points.
    """
    typical = (game.min_minutes + game.max_minutes) / 2
    if longest >= NO_LENGTH_LIMIT or typical <= longest:
        return 1.0
    return longest / typical


def _level_gap(slug: str, preferred: float, strength: float) -> float:
    """How far the game is from the preferred level; more of a MORE_IS_FINE level is no gap."""
    if slug in MORE_IS_FINE:
        return max(0.0, preferred - strength)
    return abs(strength - preferred)


def _likes_bonus(likes: frozenset[str], game: Game) -> float:
    """LIKE for each liked feature the game has, up to MOST_LIKES; what it lacks costs nothing."""
    strengths = sorted((game.strengths.get(slug, 0) / FEATURE for slug in likes), reverse=True)
    return LIKE * sum(strengths[:MOST_LIKES])


def match(player: Player, game: Game) -> float:
    # A level the game wasn't rated for says nothing either way (D86)
    parts = [
        1 - _level_gap(slug, level, game.strengths[slug]) / 5
        for slug, level in player.levels.items()
        if slug in game.strengths
    ]
    traits = sum(parts) / len(parts) if parts else 0.5
    fit = traits
    if player.preferred_minutes is not None:
        fit = (1 - LENGTH_SHARE) * traits + LENGTH_SHARE * _length_fit(
            player.preferred_minutes, game
        )
    if game.id in player.ratings:
        stars = player.ratings[game.id]
        fit = (1 - RATING_SHARE) * fit + RATING_SHARE * (stars - 1) / 4
    if player.likes:
        fit = (1 - LIKE * MOST_LIKES) * fit + _likes_bonus(player.likes, game)
    missing = sum(1 - game.strengths.get(slug, 0) / FEATURE for slug in player.musts)
    return max(0.0, fit - MUST_MISSING * missing)


def _fits(game: Game, limits: Limits) -> bool:
    """Time and age limits; expansions have to meet them as well."""
    if limits.max_minutes is not None and game.min_minutes > limits.max_minutes:
        return False
    return limits.youngest is None or game.min_age <= limits.youngest


def playable(game: Game, limits: Limits) -> tuple[bool, Game | None]:
    """Whether the game fits the limits, and which expansion it needs for the player count."""
    if not _fits(game, limits):
        return False, None
    # A game without a complexity value counts as simple
    complexity = game.strengths.get(COMPLEXITY, 0)
    if limits.max_complexity is not None and complexity > limits.max_complexity:
        return False, None
    if limits.players < game.min_players:
        return False, None
    if limits.players <= game.max_players:
        return True, None
    for expansion in sorted(game.expansions, key=lambda e: (e.max_players, e.title)):
        if limits.players <= expansion.max_players and _fits(expansion, limits):
            return True, expansion
    return False, None


def rank(
    players: list[Player], games: list[Game], limits: Limits, *, only_playable: bool = True
) -> list[Suggestion]:
    """Games best for the group first. only_playable=False keeps games outside the limits,
    for a vote whose games were fixed before someone joined."""
    suggestions = []
    for game in games:
        playable_now, expansion = playable(game, limits)
        if not playable_now and only_playable:
            continue
        matches = {player.id: match(player, game) for player in players}
        average = sum(matches.values()) / len(matches) if matches else 0.5
        disliked = [
            (player.id, slug)
            for player in players
            for slug in sorted(player.no_thanks)
            if game.strengths.get(slug, 0) > 0
        ]
        disliked_traits = {slug: game.strengths[slug] for _, slug in disliked}
        # Too little only lowers that player's own match; too much protects the group
        too_much = [
            (player.id, slug)
            for player in players
            for slug, level in sorted(player.levels.items())
            if slug not in MORE_IS_FINE and game.strengths.get(slug, 0) - level >= LEVEL_GAP
        ]
        strong = bool(too_much) or any(s >= STRONG for s in disliked_traits.values())
        # Each refused feature and each level that is far too much counts once
        penalty = sum(NO_THANKS * strength / FEATURE for strength in disliked_traits.values())
        penalty += TOO_MUCH_PENALTY * len({slug for _, slug in too_much})
        played = [player.id for player in players if game.id in player.recent]
        if played:
            penalty += RECENT_PENALTY * len(played) / len(players)
        best_count = limits.players in game.best_players
        bonus = BEST_BONUS if best_count else 0.0
        liking = {
            slug: sum(slug in player.likes for player in players) * strength
            for slug, strength in game.strengths.items()
        }
        reasons = [slug for slug, value in sorted(liking.items(), key=lambda i: -i[1]) if value]
        suggestions.append(
            Suggestion(
                game=game,
                score=average - penalty + bonus,
                matches=matches,
                reasons=reasons[:3],
                disliked=disliked,
                strongly_disliked=strong,
                too_much=too_much,
                expansion=expansion,
                details={"average": average, "penalty": penalty, "bonus": bonus},
                fits=playable_now,
                played_recently=played,
                best_count=best_count,
            )
        )
    return sorted(
        suggestions,
        key=lambda s: (
            not s.fits,
            s.strongly_disliked,
            -s.score,
            s.game.title.casefold(),
            s.game.id,
        ),
    )


def why_not(game: Game, limits: Limits) -> str | None:
    """The first limit a game misses: players, minutes, age or complexity; None if it fits."""
    if playable(game, limits)[0]:
        return None
    if limits.max_minutes is not None and game.min_minutes > limits.max_minutes:
        return "minutes"
    if limits.youngest is not None and game.min_age > limits.youngest:
        return "age"
    complexity = game.strengths.get(COMPLEXITY, 0)
    if limits.max_complexity is not None and complexity > limits.max_complexity:
        return "complexity"
    return "players"
