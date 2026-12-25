"""地面から上に、7×7の東屋を組み立てる。平らで空いたテスト用の場所で実行。"""
from pyworld import build_blueprint, chat, give_item, on_event, remember_blocks, restore_blocks

PALETTE = {
    "S": "minecraft:stone_bricks",
    "W": "minecraft:oak_planks",
    "P": "minecraft:stripped_oak_log",
    "R": "minecraft:dark_oak_planks",
    "G": "minecraft:glowstone",
}
FLOOR = [
    "SSSSSSS",
    "SWWWWWS",
    "SWWWWWS",
    "SWWWWWS",
    "SWWWWWS",
    "SWWWWWS",
    "SSSSSSS",
]
POSTS = [
    ".......",
    ".P...P.",
    ".......",
    ".......",
    ".......",
    ".P...P.",
    ".......",
]
EAVES = [
    "RRRRRRR",
    "RWWWWWR",
    "RWWWWWR",
    "RWWGWWR",
    "RWWWWWR",
    "RWWWWWR",
    "RRRRRRR",
]
ROOF = [
    ".......",
    ".RRRRR.",
    ".RRRRR.",
    ".RRRRR.",
    ".RRRRR.",
    ".RRRRR.",
    ".......",
]
TOP = [
    ".......",
    ".......",
    "..RRR..",
    "..RRR..",
    "..RRR..",
    ".......",
    ".......",
]


@on_event("run")
def build_pavilion():
    remember_blocks("pavilion")
    # 配置先と角度をここで調整。設計図に材料があるマスだけ上書きする。
    placed = build_blueprint([FLOOR, POSTS, POSTS, POSTS, EAVES, ROOF, TOP],
                             PALETTE, origin=[-3, 0, 4], rotation=0, replace=True)
    give_item("minecraft:snowball", 1)
    chat(f"東屋: {placed}ブロックを設置。雪玉で元に戻します。")


@on_event("item_use", item="minecraft:snowball")
def remove_pavilion():
    restore_blocks("pavilion")
