"""円柱、筒、直線を組み合わせて見張り台を建てる。"""
from pyworld import build_shape, chat, get_position, give_item, item_count, list_builds, on_event, remember_blocks, restore_blocks

def offset(anchor, delta):
    return [anchor[0] + delta[0], anchor[1] + delta[1], anchor[2] + delta[2]]


def part(anchor, shape, block, start, end):
    build_shape(shape, block, offset(anchor, start), offset(anchor, end), coordinates="absolute", replace=True)


@on_event("run")
def build_tower():
    pos = get_position()
    anchor = [int(pos[0] // 1), int(pos[1] // 1), int(pos[2] // 1)]
    if "tower" in list_builds():
        if item_count("minecraft:snowball") == 0:
            give_item("minecraft:snowball")
        chat("前回の見張り台の記録があります。雪玉で片付けてから、もう一度実行してください。")
        return
    remember_blocks("tower")
    # 空いている場所で使う。座標は実行時の足元が基準。
    part(anchor, "cylinder", "minecraft:stone_bricks", [-4, 0, 5], [4, 0, 13])
    part(anchor, "tube", "minecraft:stone_bricks", [-3, 1, 6], [3, 6, 12])
    part(anchor, "cylinder", "minecraft:oak_planks", [-4, 7, 5], [4, 7, 13])
    part(anchor, "tube", "minecraft:polished_andesite", [-4, 8, 5], [4, 8, 13])
    part(anchor, "line", "minecraft:stripped_oak_log", [0, 8, 9], [0, 12, 9])
    part(anchor, "line", "minecraft:yellow_wool", [1, 12, 9], [3, 12, 9])
    if item_count("minecraft:snowball") == 0:
        give_item("minecraft:snowball")
    chat("見張り台が完成。雪玉で片付け。")


@on_event("item_use", item="minecraft:snowball")
def clear_tower():
    if "tower" in list_builds():
        restore_blocks("tower")
