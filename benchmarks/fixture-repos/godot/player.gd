extends CharacterBody2D
class_name Player
@export var acceleration: float = 900.0
var target_velocity := Vector2.ZERO
func _physics_process(delta: float) -> void:
    target_velocity.x = Input.get_axis("ui_left", "ui_right") * acceleration * delta
    velocity = velocity.move_toward(target_velocity, acceleration * delta)
    move_and_slide()
