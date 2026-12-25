"""空いている場所に3×3の石の目印を作る。テストワールド用。"""
from pyworld import build_blueprint, chat, remember_blocks

palette = {"S": "minecraft:stone_bricks"}
lower = ["SSS", "S.S", "SSS"]
upper = ["S.S", "...", "S.S"]

remember_blocks("starter-build")
count = build_blueprint([lower, upper], palette, origin=[-1, 0, 3], replace=False)
chat(f"石レンガを {count} 個置きました。")
