import pytest

from casa_ludica.ranking import Game, Limits, Player, match, rank


def game(title="G", players=(2, 4), minutes=(30, 60), age=0, expansions=(), **strengths):
    return Game(
        id=hash(title) % 10_000,
        title=title,
        min_players=players[0],
        max_players=players[1],
        min_minutes=minutes[0],
        max_minutes=minutes[1],
        min_age=age,
        strengths=strengths,
        expansions=expansions,
    )


def player(number=1, no_thanks=(), minutes=None, **scores):
    liked = frozenset(slug for slug, score in scores.items() if score > 0)
    return Player(number, f"P{number}", liked, frozenset(no_thanks), minutes)


def titles(suggestions):
    return [s.game.title for s in suggestions]


def test_every_liked_feature_adds_the_same():
    fan = player(dice=1, cards=1)  # likes both (D105)
    neutral = 0.7 * 0.5  # no preferred levels: half, scaled to make room for the likes
    assert match(fan, game(luck=5)) == pytest.approx(neutral)
    assert match(fan, game(dice=5)) == pytest.approx(neutral + 0.1)
    assert match(fan, game(cards=5)) == pytest.approx(neutral + 0.1)
    assert match(fan, game(dice=5, cards=5)) == pytest.approx(neutral + 0.2)


def test_liking_another_feature_never_lowers_a_game():
    """Liking dice as well doesn't cost card games anything (D129)."""
    cards_only = Player(1, "P1", frozenset({"cards"}), levels={"planning": 3})
    both = Player(2, "P2", frozenset({"cards", "dice"}), levels={"planning": 3})
    card_game = game(cards=5, planning=3)
    assert match(both, card_game) == pytest.approx(match(cards_only, card_game))
    assert match(both, card_game) == pytest.approx(0.8)


def test_liked_features_add_up_to_three():
    many = player(dice=1, cards=1, bluffing=1, dexterity=1, cooperative=1)
    base = 0.7 * 0.5
    assert match(many, game(dice=5)) == pytest.approx(base + 0.1)
    assert match(many, game(dice=5, cards=5)) == pytest.approx(base + 0.2)
    assert match(many, game(dice=5, cards=5, bluffing=5)) == pytest.approx(base + 0.3)
    assert match(many, game(dice=5, cards=5, bluffing=5, dexterity=5)) == pytest.approx(base + 0.3)


def test_a_full_match_needs_three_likes_and_a_perfect_rest():
    fan = Player(
        1,
        "P1",
        frozenset({"dice", "cards", "bluffing"}),
        preferred_minutes=60,
        levels={"luck": 3},
        ratings={7: 5},
    )
    best = Game(7, "Best", 2, 4, 30, 60, 0, {"dice": 5, "cards": 5, "bluffing": 5, "luck": 3})
    assert match(fan, best) == pytest.approx(1)
    worst = Game(7, "Worst", 2, 4, 600, 600, 0, {"luck": 0})
    unrated = Player(1, "P1", frozenset({"dice"}), preferred_minutes=60, levels={"luck": 5})
    assert 0 <= match(unrated, worst) < 0.1


def test_likes_scale_length_and_ratings_too():
    """For a player with likes, length and own ratings are part of the 0.7 (D129)."""
    rated = Player(1, "P1", frozenset({"dice"}), levels={"luck": 3}, ratings={7: 1})
    game_ = Game(7, "G", 2, 4, 30, 60, 0, {"dice": 5, "luck": 3})
    assert match(rated, game_) == pytest.approx(0.7 * 0.7 + 0.1)


def test_a_mixed_group_adds_likes_on_average_and_refusals_in_full():
    fan = Player(1, "Fan", frozenset({"cards"}), levels={"luck": 3})
    quiet = Player(2, "Quiet", frozenset(), levels={"luck": 3})
    result = rank([fan, quiet], [game("Plain", luck=3), game("Cards", cards=5, luck=3)], Limits(2))
    assert titles(result) == ["Cards", "Plain"]
    assert result[0].matches == {1: pytest.approx(0.8), 2: pytest.approx(1)}
    assert result[0].score - result[1].score == pytest.approx(0.1 / 2)
    picky = Player(2, "Picky", frozenset(), frozenset({"cards"}), levels={"luck": 3})
    refused = rank([fan, picky], [game("Cards", cards=5, luck=3)], Limits(2))[0]
    assert refused.details["penalty"] == pytest.approx(0.2)
    assert refused.strongly_disliked


def test_a_must_have_the_game_lacks_costs_a_tenth():
    """D130: "Unbedingt" counts like a like when the game has it and costs 0.1 when it doesn't."""
    keen = Player(1, "P1", frozenset({"cards"}), musts=frozenset({"cards"}), levels={"luck": 3})
    fan = Player(1, "P1", frozenset({"cards"}), levels={"luck": 3})
    with_cards, without = game("Cards", cards=5, luck=3), game("Plain", luck=3)
    assert match(keen, with_cards) == match(fan, with_cards) == pytest.approx(0.8)
    assert match(fan, without) == pytest.approx(0.7)
    assert match(keen, without) == pytest.approx(0.6)


def test_a_must_have_never_moves_a_game_below_the_line():
    keen = Player(1, "P1", frozenset({"cards"}), musts=frozenset({"cards"}), levels={"luck": 3})
    other = Player(2, "P2", frozenset(), levels={"luck": 3})
    result = rank([keen, other], [game("Plain", luck=3)], Limits(2))[0]
    assert not result.strongly_disliked and not result.disliked
    assert result.details["penalty"] == 0
    assert result.score == pytest.approx((0.6 + 1) / 2)  # averaged like the likes


def test_the_match_never_goes_below_zero():
    picky = Player(
        1,
        "P1",
        frozenset({"a", "b", "c", "d"}),
        musts=frozenset({"a", "b", "c", "d"}),
        levels={"luck": 5},
    )
    assert match(picky, game(luck=0)) == 0


def test_the_owners_example_likes_a_and_b_refuses_c():
    """+1 per liked feature, -2 per refused one; a refused feature still means below the line."""
    me = Player(1, "Me", frozenset({"dice", "cards"}), frozenset({"conflict"}), levels={"luck": 3})
    games = [
        game("ABC", dice=5, cards=5, conflict=5, luck=3),
        game("A", dice=5, luck=3),
        game("AB", dice=5, cards=5, luck=3),
        game("C", conflict=5, luck=3),
        game("AC", dice=5, conflict=5, luck=3),
        game("None", luck=3),
    ]
    result = rank([me], games, Limits(2))
    assert titles(result) == ["AB", "A", "None", "ABC", "AC", "C"]
    scores = {s.game.title: s.score for s in result}
    assert scores["ABC"] == pytest.approx(scores["None"])
    assert scores["A"] - scores["None"] == pytest.approx(0.1)
    assert scores["C"] - scores["None"] == pytest.approx(-0.2)
    assert [s.strongly_disliked for s in result] == [False] * 3 + [True] * 3


def test_more_than_the_preferred_little_waiting_costs_nothing():
    """Nobody minds waiting less (D118)."""
    patient = Player(1, "P1", frozenset(), levels={"fast": 1})
    impatient = Player(2, "P2", frozenset(), levels={"fast": 4})
    assert match(patient, game(fast=5)) == match(patient, game(fast=1)) == pytest.approx(1)
    assert match(impatient, game(fast=2)) == pytest.approx(1 - 2 / 5)
    result = rank([patient, impatient], [game("Quick", fast=5)], Limits(2))
    assert not result[0].too_much
    assert not result[0].strongly_disliked


def test_player_without_opinions_matches_everything_by_half():
    assert match(player(), game(dice=5)) == 0.5
    assert match(player(dice=0), game()) == 0.5


def test_longest_length_counts_for_a_fifth():
    likes_short = Player(1, "P1", frozenset(), preferred_minutes=30, levels={"luck": 3})
    assert match(likes_short, game(minutes=(30, 30), luck=3)) == pytest.approx(1)
    assert match(likes_short, game(minutes=(60, 60), luck=3)) == pytest.approx(0.9)
    assert match(likes_short, game(minutes=(300, 300), luck=3)) == pytest.approx(0.8 + 0.02)


def test_shorter_games_keep_the_full_length_share():
    """Short games are often played several rounds (D117)."""
    likes_long = Player(1, "P1", frozenset(), preferred_minutes=120, levels={"luck": 3})
    for minutes in [(10, 20), (30, 45), (120, 120)]:
        assert match(likes_long, game(minutes=minutes, luck=3)) == pytest.approx(1)
    assert match(likes_long, game(minutes=(180, 300), luck=3)) == pytest.approx(0.8 + 0.1)


def test_the_slider_end_means_no_length_limit():
    """180+ reads "this long or longer" (D117)."""
    anything = Player(1, "P1", frozenset(), preferred_minutes=180, levels={"luck": 3})
    assert match(anything, game(minutes=(240, 360), luck=3)) == pytest.approx(1)


def test_group_ranking_prefers_what_most_like():
    group = [player(1, dice=5), player(2, dice=4, cards=5), player(3, dice=1)]
    result = rank(group, [game("Cards", cards=5), game("Dice", dice=5)], Limits(3))
    assert titles(result) == ["Dice", "Cards"]
    assert result[0].reasons[0] == "dice"


@pytest.mark.parametrize("fans", [2, 3, 4, 8])
def test_game_built_around_a_disliked_trait_comes_after_all_others(fans):
    group = [player(n, dice=5) for n in range(fans)] + [player(99, no_thanks={"dice"})]
    games = [
        game("Dice", players=(2, 10), dice=5),
        game("Bland", players=(2, 10)),
        game("Some dice", players=(2, 10), dice=3),
    ]
    result = rank(group, games, Limits(fans + 1))
    assert titles(result)[0] == "Bland"
    assert [s.strongly_disliked for s in result] == [False, True, True]
    assert result[1].disliked == [(99, "dice")]


def test_weak_disliked_trait_costs_points():
    group = [player(1, cards=5), player(2, no_thanks={"dice"})]
    result = rank(group, [game("A", cards=4, dice=2), game("B", cards=3)], Limits(2))
    assert titles(result) == ["B", "A"]
    assert not result[1].strongly_disliked
    assert result[1].details["penalty"] == pytest.approx(0.08)


def test_each_disliked_trait_counts_once_and_different_ones_add_up():
    same = [player(1, no_thanks={"dice"}), player(2, no_thanks={"dice"})]
    different = [player(1, no_thanks={"dice"}), player(2, no_thanks={"conflict"})]
    weak = game(dice=2, conflict=2)
    assert rank(same[:1], [weak], Limits(2))[0].details["penalty"] == pytest.approx(0.08)
    assert rank(same, [weak], Limits(2))[0].details["penalty"] == pytest.approx(0.08)
    assert rank(different, [weak], Limits(2))[0].details["penalty"] == pytest.approx(0.16)


@pytest.mark.parametrize(
    "limits, fits",
    [
        (Limits(players=1), False),
        (Limits(players=2), True),
        (Limits(players=5), False),
        (Limits(players=3, max_minutes=29), False),
        (Limits(players=3, max_minutes=30), True),
        (Limits(players=3, youngest=9), False),
        (Limits(players=3, youngest=10), True),
        (Limits(players=3, max_complexity=2.5), False),
        (Limits(players=3, max_complexity=3), True),
    ],
)
def test_limits_filter_games(limits, fits):
    result = rank([player()], [game(minutes=(30, 90), age=10, complexity=3)], limits)
    assert bool(result) is fits


def test_expansion_can_raise_the_player_count():
    small, large = game("Plus 2", players=(5, 6)), game("Plus 4", players=(5, 8))
    base = game("Base", players=(2, 4), expansions=(large, small))
    assert rank([player()], [base], Limits(4))[0].expansion is None
    assert rank([player()], [base], Limits(6))[0].expansion == small
    assert rank([player()], [base], Limits(7))[0].expansion == large
    assert rank([player()], [base], Limits(9)) == []


def test_ties_are_sorted_by_title():
    result = rank([player()], [game("b"), game("A"), game("c")], Limits(2))
    assert titles(result) == ["A", "b", "c"]


def test_empty_group():
    assert titles(rank([], [game("A")], Limits(2))) == ["A"]


def test_expansion_has_to_meet_time_and_age_limits():
    long = game("Long", players=(5, 6), minutes=(120, 180), age=14)
    base = game("Base", players=(2, 4), minutes=(30, 45), age=8, expansions=(long,))
    assert rank([player()], [base], Limits(6, max_minutes=60)) == []
    assert rank([player()], [base], Limits(6, youngest=10)) == []
    assert rank([player()], [base], Limits(6, max_minutes=120, youngest=14))[0].expansion == long


def test_below_the_line_more_dislikes_come_last():
    group = [
        player(1, planning=5, no_thanks={"dice"}),
        player(2, planning=5, no_thanks={"conflict"}),
    ]
    games = [
        game("Both", dice=5, conflict=5, planning=5),
        game("Dice only", dice=5, planning=5),
        game("Calm", planning=2),
    ]
    result = rank(group, games, Limits(2))
    assert titles(result) == ["Calm", "Dice only", "Both"]
    assert result[2].details["penalty"] == pytest.approx(0.4)


def test_far_from_a_preferred_level_goes_below_the_line():
    calm = Player(1, "Clara", frozenset({"cards"}), levels={"conflict": 0.5})
    fans = [player(n, cards=5) for n in (2, 3, 4)]
    games = [
        game("Coup", players=(2, 6), cards=5, conflict=5),
        game("Bit rough", players=(2, 6), cards=5, conflict=3.5),
        game("Calm", players=(2, 6), cards=1),
    ]
    result = rank([calm, *fans], games, Limits(4))
    assert titles(result) == ["Bit rough", "Calm", "Coup"]
    assert result[2].strongly_disliked
    assert result[2].too_much == [(1, "conflict")]
    assert not result[0].too_much


def test_too_little_only_lowers_the_own_match():
    thinker = Player(1, "Anna", frozenset(), levels={"complexity": 5})
    result = rank([thinker], [game("Light", complexity=0), game("Heavy", complexity=4)], Limits(2))
    assert titles(result) == ["Heavy", "Light"]
    assert not result[1].too_much
    assert not result[1].strongly_disliked


def test_own_ratings_count_for_three_tenths():
    plain = Player(1, "P1", frozenset())
    loved = Player(1, "P1", frozenset(), ratings={hash("G") % 10_000: 5})
    hated = Player(1, "P1", frozenset(), ratings={hash("G") % 10_000: 1})
    assert match(plain, game()) == pytest.approx(0.5)
    assert match(loved, game()) == pytest.approx(0.7 * 0.5 + 0.3)
    assert match(hated, game()) == pytest.approx(0.7 * 0.5)
    assert match(loved, game("Other")) == pytest.approx(0.5)  # only that game


def test_rated_games_move_up_and_down():
    first, second = game("A", dice=5), game("B", dice=5)
    fan = Player(1, "P1", frozenset({"dice"}), ratings={second.id: 5, first.id: 2})
    assert titles(rank([fan], [first, second], Limits(players=2))) == ["B", "A"]


def test_recent_plays_give_way_in_proportion():
    played, fresh = game("A"), game("B")
    one = Player(1, "P1", frozenset(), recent=frozenset({played.id}))
    two = Player(2, "P2", frozenset())
    ranked = rank([one, two], [played, fresh], Limits(players=2))
    assert titles(ranked) == ["B", "A"]
    assert ranked[1].played_recently == [1]
    assert ranked[1].details["penalty"] == pytest.approx(0.05)
    assert ranked[1].details["average"] == pytest.approx(0.5)  # the match itself is unchanged


def test_bggs_best_player_count_breaks_a_close_call():
    from dataclasses import replace

    plain, best = game("Plain"), replace(game("Best"), best_players=frozenset({3}))
    group = [player(1), player(2)]
    assert titles(rank(group, [plain, best], Limits(players=3))) == ["Best", "Plain"]
    first = rank(group, [plain, best], Limits(players=3))[0]
    assert first.best_count and first.details["bonus"] == 0.05
    # For another count it is just another game
    four = rank(group, [plain, best], Limits(players=4))
    assert titles(four) == ["Best", "Plain"]  # equal scores: by title
    assert not any(s.best_count for s in four)
    assert {s.score for s in four} == {0.5}


def test_the_best_count_is_small_next_to_what_players_like():
    from dataclasses import replace

    liked = game("Liked", dice=5)
    best = replace(game("Best"), best_players=frozenset({2}))
    assert titles(rank([player(dice=5)], [best, liked], Limits(players=2)))[0] == "Liked"


def test_levels_a_game_was_not_rated_for_are_skipped():
    calm_fan = Player(1, "Bo", frozenset(), levels={"luck": 0, "planning": 5})
    rated = game("Rated", planning=5, luck=0)
    unrated_luck = game("Unrated luck", planning=5)
    assert match(calm_fan, rated) == match(calm_fan, unrated_luck) == 1
    # Unrated altogether: no opinion either way
    assert match(calm_fan, game("Unrated")) == 0.5


def test_unrated_levels_are_never_too_much():
    calm = Player(1, "Clara", frozenset(), levels={"conflict": 0, "complexity": 1})
    result = rank([calm], [game("Unrated")], Limits(players=2, max_complexity=2))
    assert result[0].too_much == [] and result[0].fits


def test_little_of_a_level_rules_nothing_out():
    """Levels have no "no thanks" (D115): someone who wants little luck (1) ranks games by how
    close they are; only a game 4 or more above that (luck 5) goes below the line."""
    calm = Player(1, "Clara", frozenset(), levels={"luck": 1})
    games = [
        game("Dice fest", players=(2, 6), luck=5),
        game("Some", players=(2, 6), luck=3),
        game("A bit", players=(2, 6), luck=2),
        game("Chess", players=(2, 6), luck=0),
    ]
    result = rank([calm, player(2)], games, Limits(2))
    assert titles(result)[2:] == ["Some", "Dice fest"]  # 0 and 2 are as close to 1
    assert not any(s.disliked or s.strongly_disliked for s in result[:3])
    assert result[3].too_much == [(1, "luck")]
    assert match(calm, game(luck=1)) == 1
