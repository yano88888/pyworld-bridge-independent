"""平らなテストワールド用。一人用のチェックポイントタイムアタック。"""
from pyworld import build_blueprint, chat, game_tick, get_dimension, get_position, give_item, in_region, on_event, remember_blocks, restore_blocks, set_actionbar, title

LIMIT = 25
# 記号ごとに「名前・x・z」。順番や座標を変えると別のコースになる。
TRACK = [
    ("スタート", 0, 3),
    ("青ゲート", 5, 5),
    ("黄ゲート", -5, 10),
    ("ゴール", 0, 15),
]
MATERIALS = {
    "S": "minecraft:emerald_block",
    "B": "minecraft:blue_wool",
    "Y": "minecraft:yellow_wool",
    "G": "minecraft:gold_block",
}
SYMBOLS = "SBYG"
STATE = {"step": 0, "started": None, "best": None, "built": False, "armed": True}
p = get_position()
ORIGIN = [int(p[0] // 1), int(p[1] // 1), int(p[2] // 1)]
DIMENSION = get_dimension()


def step_zone(index):
    label, dx, dz = TRACK[index][0], TRACK[index][1], TRACK[index][2]
    x, y, z = ORIGIN[0] + dx, ORIGIN[1], ORIGIN[2] + dz
    return in_region([x - 1, y, z - 1], [x + 1, y + 2, z + 1])


@on_event("run")
def setup_course():
    remember_blocks("track")
    for i, row in enumerate(TRACK):
        marker = SYMBOLS[i]
        # 地面の3×3だけを、一時的に目印に置き換える。
        line = marker + marker + marker
        origin = [ORIGIN[0] + row[1] - 1, ORIGIN[1] - 1, ORIGIN[2] + row[2] - 1]
        build_blueprint([[line, line, line]], MATERIALS, origin=origin, coordinates="absolute", replace=True)
    STATE["built"] = True
    give_item("minecraft:snowball", 1)
    chat("緑 → 青 → 黄 → 金。片付けは雪玉を投げてください。")


@on_event("interval", seconds=0.1)
def race_loop():
    if not STATE["built"] or get_dimension() != DIMENSION:
        return
    now = game_tick()
    if STATE["started"] is None:
        if not step_zone(0):
            STATE["armed"] = True
            return
        if STATE["armed"]:
            STATE["started"] = now
            STATE["step"] = 1
            STATE["armed"] = False
            title("スタート！")
        return
    elapsed = now - STATE["started"]
    if elapsed >= LIMIT * 20:
        STATE["started"] = None
        title("時間切れ")
        chat("緑のスタートからやり直せます。")
        return
    step = STATE["step"]
    if step_zone(step):
        step += 1
        STATE["step"] = step
        if step == len(TRACK):
            STATE["started"] = None
            if STATE["best"] is None or elapsed < STATE["best"]:
                STATE["best"] = elapsed
                title("ゴール！ 自己ベスト")
            else:
                title("ゴール！")
            chat(f"今回 {elapsed / 20}秒 / ベスト {STATE['best'] / 20}秒")
            return
    set_actionbar(f"次: {TRACK[step][0]} / 残り {LIMIT - elapsed // 20}秒")


@on_event("item_use", item="minecraft:snowball")
def clean_up():
    STATE["built"] = False
    STATE["started"] = None
    restore_blocks("track")
    title("コースを片付けました")
