# 夜に1体だけ出して、討伐または時間切れで時計を元に戻します。
from pyworld import get_time, set_time, spawn_mob, give_item, set_actionbar, on_event, set_score, get_score, add_score, title

def finish(message):
    set_time(get_score("元の時刻"))
    set_score("受付中", 0)
    title(message)

@on_event("run")
def start():
    set_score("元の時刻", get_time())
    set_score("残り秒", 40)
    set_score("受付中", 1)
    set_time(14000)
    give_item("minecraft:stone_sword")
    spawn_mob("minecraft:zombie", z=4)
    title("夜のチャレンジ")

@on_event("interval", seconds=1)
def countdown():
    if get_score("受付中") == 1:
        add_score("残り秒", -1)
        set_actionbar(f"残り {get_score('残り秒')} 秒")
        if get_score("残り秒") <= 0:
            finish("時間切れ")

@on_event("mob_kill", mob="minecraft:zombie")
def clear():
    if get_score("受付中") == 1:
        finish("クリア")
