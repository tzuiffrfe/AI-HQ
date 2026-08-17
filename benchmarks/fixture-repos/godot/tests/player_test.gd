extends GutTest
func test_player_is_typed() -> void:
    assert_true(Player.new() is CharacterBody2D)
