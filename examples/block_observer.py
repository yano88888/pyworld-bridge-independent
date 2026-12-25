# 独立版のテストワールドでブロックを置いて、右クリックしてみよう。
from pyworld import chat, event_data, on_event, set_actionbar

counts = {}

@on_event("place")
def count_block():
    info = event_data()
    block = info["block"]
    counts[block] = counts.get(block, 0) + 1
    set_actionbar(f"{block}: {counts[block]}個目")

@on_event("interact_block")
def inspect_block():
    data = event_data()
    chat(f"{data['block']} @ {data['x']}, {data['y']}, {data['z']}")
    for index, item in enumerate(counts.items(), 1):
        chat(f"{index}. {item[0]}: {item[1]}個")
