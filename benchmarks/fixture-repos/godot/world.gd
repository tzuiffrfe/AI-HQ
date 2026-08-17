extends Node2D
@onready var player: Player = $Player
func _process(_delta: float) -> void:
    for enemy in get_tree().get_nodes_in_group("enemies"):
        enemy.position = enemy.position.lerp(player.position, 0.1)
