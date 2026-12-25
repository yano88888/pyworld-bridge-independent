"""平らな試験ワールド用。青と赤の鍵を集めて、金の出口に入る。"""
from pyworld import build_shape, chat, event_data, get_position, give_item, list_builds, on_event, remember_blocks, restore_blocks, title, unwatch_region, watch_region

STATE = {"blue": False, "red": False, "open": False, "won": False, "ready": False}

def offset(anchor, delta):
    return [anchor[0] + delta[0], anchor[1] + delta[1], anchor[2] + delta[2]]


def marker(anchor, block, start, end):
    build_shape("box", block, offset(anchor, start), offset(anchor, end), coordinates="absolute", replace=True)


@on_event("run")
def setup():
    pos = get_position()
    anchor = [int(pos[0] // 1), int(pos[1] // 1), int(pos[2] // 1)]
    give_item("minecraft:snowball")
    remember_blocks("treasure_markers")
    marker(anchor, "minecraft:blue_wool", [-5, -1, 5], [-3, -1, 7])
    marker(anchor, "minecraft:red_wool", [3, -1, 5], [5, -1, 7])
    marker(anchor, "minecraft:gold_block", [-1, -1, 14], [1, -1, 16])
    remember_blocks("treasure_gate")
    build_shape("box", "minecraft:iron_block", offset(anchor, [-1, 0, 11]), offset(anchor, [1, 2, 11]), coordinates="absolute")
    watch_region("blue", offset(anchor, [-5, 0, 5]), offset(anchor, [-3, 3, 7]))
    watch_region("red", offset(anchor, [3, 0, 5]), offset(anchor, [5, 3, 7]))
    watch_region("exit", offset(anchor, [-1, 0, 14]), offset(anchor, [1, 3, 16]))
    STATE["ready"] = True
    chat("青と赤の床を両方踏んでから金の出口へ。雪玉で片付け。")


@on_event("enter_region", region="blue")
@on_event("enter_region", region="red")
def collect_key():
    region = event_data()["region"]
    if not STATE["ready"] or STATE[region]:
        return
    STATE[region] = True
    chat(f"{region}の鍵を入手")
    if STATE["blue"] and STATE["red"]:
        left = restore_blocks("treasure_gate")
        STATE["open"] = True
        if left:
            chat("鍵は揃いましたが、変更されたゲートの一部は残っています。")
        title("出口が開いた！")


@on_event("enter_region", region="exit")
def try_exit():
    if not STATE["ready"] or STATE["won"]:
        return
    if not STATE["open"]:
        chat("鍵が二つ必要です。青と赤の床を探してください。")
        return
    STATE["won"] = True
    title("宝物庫クリア！")


@on_event("item_use", item="minecraft:snowball")
def cleanup():
    STATE["ready"] = False
    for name in ["blue", "red", "exit"]:
        unwatch_region(name)
    for name in ["treasure_gate", "treasure_markers"]:
        if name in list_builds():
            restore_blocks(name)
