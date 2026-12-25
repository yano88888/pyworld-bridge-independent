# 「普通のPython」タブで実行。マイクラとの接続は不要です。
name = input("名前: ")
stock = {"りんご": 3, "パン": 2}

def total(items, extra=0):
    return sum(items.values()) + extra

for item, count in stock.items():
    print(f"{item}: {count}個")
print(f"{name}さんの合計: {total(stock, 1)}個")
