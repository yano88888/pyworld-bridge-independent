"""Searchable, local reference matching the Bedrock Python subset."""
import re
from pathlib import Path
from compiler import ACTIONS, VALUES, EVENTS

_INFO = """
chat(text)|自分のチャットに文字を表示
title(text)|画面中央にタイトルを表示
wait(seconds)|指定した秒数だけ待機
place_block(block_id, x=0, y=-1, z=1, coordinates="relative")|1ブロックを設置
fill_blocks(block_id, start, end, coordinates="absolute")|2点の間のブロックを一括設置
give_item(item_id, count=1)|アイテムを受け取る
teleport(x=0, y=0, z=0, coordinates="relative")|プレイヤーを移動
spawn_mob(mob_id, x=0, y=0, z=2, coordinates="relative")|Mobを召喚
set_score(name="得点", value=..., scope="player")|実行中の得点を設定。valueは必須
add_score(name="得点", value=..., scope="player")|得点を増減。valueは必須
get_score(name="得点", scope="player")|実行中の得点を取得
reset_score(name="得点", scope="player")|実行中の得点を0に戻す
set_time(ticks)|時刻を0〜23999 tickで設定
set_weather(weather, seconds=60)|天候をclear／rain／thunderに変更
run_command(command)|統合版コマンドを1行実行し、成功数を返す
try_command(command)|コマンドの結果をok／count／errorの辞書で返す。未対応命令や上限超過はエラー
command_names()|転送できるコマンドの一覧
set_health(value)|自分の体力を設定
apply_effect(effect, seconds=10, level=1)|効果を付ける
set_actionbar(text)|ホットバーの上に文字を表示
set_subtitle(text)|タイトルの補足を更新
play_sound(sound, volume=1, pitch=1)|ゲーム内サウンドIDを指定
add_experience(amount, unit="points")|経験値。unitはpointsまたはlevels
add_tag(tag)|自分にタグを追加
remove_tag(tag)|自分からタグを削除
has_tag(tag)|自分がタグを持っているか判定
set_game_mode(mode)|自分のゲームモードを変更
set_difficulty(difficulty)|難易度を変更
set_game_rule(rule, enabled)|一部のゲームルールをTrue／Falseで変更
remember_blocks(name="作品")|ブロックの変更を記録し始める
restore_blocks(name="作品")|記録からブロックを復元。ほかで変更された位置は触らない
heal(amount=20)|体力を回復
clear_effect(effect)|指定した効果を解除
build_blueprint(layers, palette, origin=[0,0,3], rotation=0, mirror=False, replace=True, coordinates="relative")|設計図を建築。標準で上書き。保護するなら replace=False
build_shape(shape, block_id, start, end, coordinates="relative", replace=True)|2点から線・箱・円柱などを建築。保護するなら replace=False
watch_region(name, start, end, coordinates="absolute")|範囲への出入りを監視
unwatch_region(name)|エリア監視を解除
get_time()|時刻を取得
player_name()|自分の名前
player_health()|自分の体力
player_x()|自分のX座標
player_y()|自分のY座標
player_z()|自分のZ座標
is_sneaking()|自分がしゃがんでいるか
item_count(item_id)|指定アイテムの所持数
event_data()|処理中のイベントの情報
get_position()|自分の座標[x,y,z]
get_dimension()|自分がいる次元のID
block_at(x=0, y=-1, z=0, coordinates="relative")|指定位置のブロックIDまたはNone
count_mobs(mob_id="all", radius=8)|周辺のMob数
str(value)|値を文字列に変換
int(value)|値を整数に変換
float(value)|値を数値に変換
bool(value)|値をTrue／Falseに変換
len(value)|要素数または文字数
abs(value)|絶対値
min(values)|最小値
max(values)|最大値
round(value)|整数に丸める
range(start, stop, step=1)|整数の範囲。range(stop)も可
sum(items, start=0)|合計
enumerate(items, start=0)|番号と値の組を並べる
sorted(items, reverse=False)|並べ替えたリスト
game_tick()|現在のゲームtick
random_int(start, end)|両端を含む整数の乱数
in_region(start, end)|自分が2点で囲む範囲内にいるか
list_builds()|現在の接続で保持している建築記録名
list_regions()|実行中に監視しているエリア名
script_api(name, options={})|専用のScript API操作を呼び出す
script_api_names()|対応するScript API操作名一覧
on_event(name, **filters)|関数にイベントを登録するデコレーター
"""
REFERENCES = {}
REPO = Path(__file__).resolve().parent
for row in _INFO.strip().splitlines():
    signature, description = row.split("|", 1)
    name = signature.split("(", 1)[0]
    stub = "@on_event(\"\")" if name == "on_event" else name + "()"
    REFERENCES[name] = (signature, description, stub)
assert set(REFERENCES) == ACTIONS | VALUES | {"on_event"}

for event in EVENTS:
    REFERENCES["イベント " + event] = ("@on_event(" + repr(event) + ")", "イベントを関数に登録", "@on_event(" + repr(event) + ")")

catalog = (REPO / "pack" / "scripts" / "command_tools.js")
# Distribution ZIP extracts the mcpack separately; use the same catalog when read from the archive.
if catalog.is_file():
    command_source = catalog.read_text(encoding="utf-8")
    api_source = (catalog.parent / "runtime.js").read_text(encoding="utf-8")
else:
    from zipfile import ZipFile
    matches = sorted(REPO.glob("PyWorld-Bridge-*.mcpack")) or sorted(REPO.glob("PyWorld-Independent-*.mcpack"))
    if matches:
        with ZipFile(matches[-1]) as pack:
            command_source = pack.read("scripts/command_tools.js").decode()
            api_source = pack.read("scripts/runtime.js").decode()
    else:
        command_source = api_source = ""

if command_source:
    definition = command_source.split(").split", 1)[0]
    for name in " ".join(re.findall(r'"([a-z ]+)"', definition)).split():
        REFERENCES["/" + name] = ("/" + name, "統合版コマンド。引数の詳細は公式リファレンスを参照", 'run_command("/' + name + '")')
for name in re.findall(r'^\s*"([a-z_]+\.[a-z_]+)":o=>', api_source, re.M):
    REFERENCES[name] = ('script_api("' + name + '", {...})', "操作ごとの引数は同梱の命令リファレンスを参照", 'script_api("' + name + '")')

def matching_entries(query):
    words = query.casefold().split()
    return sorted(
        name for name, details in REFERENCES.items()
        if all(word in " ".join((name, *details[:2])).casefold() for word in words)
    )
