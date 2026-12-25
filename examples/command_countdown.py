# テストワールドで開いてから「マイクラで実行」
from pyworld import set_actionbar, run_command, wait

for left in range(3, 0, -1):
    set_actionbar(f"あと {left} 秒")
    wait(1)
run_command("/title @s title 出発！")
