FUNCTIONS = "@表示・時間\nchat|text: str（最大1000文字）|None|chat(\"準備完了\")\ntitle|text: str（最大1000文字）|None|title(\"ゴール！\")\nwait|seconds: float（0〜3600）|None|wait(0.5)|ゲームのtickで待ちます。待機後に次の行へ進みます。\nset_actionbar|text: str（最大1000文字）|None|set_actionbar(\"残り3個\")\nset_subtitle|text: str（最大1000文字）|None|set_subtitle(\"次のステージ\")\nplay_sound|sound: str（ゲーム内効果音ID）; volume: float = 1（0〜4）; pitch: float = 1（0.1〜4）|None|play_sound(\"random.click\", volume=0.5)\nget_time|なし|int：その日の時刻（tick）|ticks = get_time()\nset_time|ticks: int（0〜23999）|None|set_time(6000)\nset_weather|weather: str（\"clear\" / \"rain\" / \"thunder\"）; seconds: float = 60|None|set_weather(\"clear\", seconds=30)|APIの実装がない環境では weather コマンドを利用してください。秒数はゲームtickに変換します。\ngame_tick|なし|int：処理中のゲームtick|started = game_tick()\n@建築・移動・検知\nplace_block|block_id: str; x: float = 0; y: float = -1; z: float = 1; coordinates: str = \"relative\"|None|place_block(\"minecraft:stone\", 0, 0, 3)|指定位置のブロックを置き換えます。空き確認が必要なら build_shape(..., replace=False)。\nfill_blocks|block_id: str; start, end: 座標 [x,y,z]; coordinates: str = \"absolute\"|None|fill_blocks(\"minecraft:stone\", [0,0,3], [2,0,3], coordinates=\"relative\")|範囲は両端を含みます。通常32768ブロック、記録中4096ブロックまで。既存を置き換えます。\nbuild_shape|shape: str（\"line\" / \"box\" / \"frame\" / \"shell\" / \"cylinder\" / \"tube\"）; block_id: str; start, end: 座標; coordinates: str = \"relative\"; replace: bool = True|int：設置数|result = build_shape(\"line\", \"minecraft:stone\", [0,0,3], [2,0,3])|4096ブロックまで。replace=Falseは配置前に重なりを確認し、重なりがあれば停止。\nbuild_blueprint|layers: list（下から順に文字列の行を入れた層。空きは .）; palette: dict（記号 → ブロックID）; origin: 座標 = [0,0,3]; rotation: int = 0（0 / 90 / 180 / 270）; mirror: bool = False; replace: bool = True; coordinates: str = \"relative\"|int：設置数|result = build_blueprint([[\"AA\", \"A.\"]], {\"A\": \"minecraft:stone\"})|32列×32行×24層、設置4096ブロックまで。層間の幅と奥行きを揃えます。既定で上書き。保護するには replace=False。\nremember_blocks|name: str = \"作品\"（最大32文字）|None|remember_blocks(\"west-gate\")|建築前に呼びます。最大8件、1件4096ブロック。同じ名前の未復元記録は上書きしません。\nrestore_blocks|name: str = \"作品\"（最大32文字）|int：復元できず残った記録数（0なら完了）|remaining = restore_blocks(\"west-gate\")|同じ接続の記録のみ。別操作で変わったブロックや未読み込みの位置は復元しません。\nlist_builds|なし|list[str]：同じ接続の建築記録名|names = list_builds()\nteleport|x, y, z: float = 0; coordinates: str = \"relative\"|None|teleport(y=2)|省略した軸は0。絶対座標の場合は位置0を指すので、3軸を明示してください。\nspawn_mob|mob_id: str; x: float = 0; y: float = 0; z: float = 2; coordinates: str = \"relative\"|None：この関数ではエンティティIDを取得しない|spawn_mob(\"minecraft:pig\")|IDが必要なら Script API の entity.spawn を使います。\nget_position|なし|list[float]：現在位置 [x,y,z]|x, y, z = get_position()\nget_dimension|なし|str：次元ID|dimension = get_dimension()\nblock_at|x: float = 0; y: float = -1; z: float = 0; coordinates: str = \"relative\"|str または None：ブロックIDまたは取得不可|material = block_at()\ncount_mobs|mob_id: str = \"all\"; radius: int = 8（1〜64）|int：周囲のMob数（検索最大256）|pigs = count_mobs(\"minecraft:pig\", radius=12)\nin_region|start, end: 絶対座標 [x,y,z]|bool：自分の位置が範囲内か|inside = in_region([0,60,0], [10,70,10])\nwatch_region|name: str（最大48文字）; start, end: 座標; coordinates: str = \"absolute\"|None|watch_region(\"gate\", [0,0,3], [2,2,5], coordinates=\"relative\")|実行中最大32件。登録した瞬間の座標で固定。enter_region／leave_region と組み合わせます。\nunwatch_region|name: str（最大48文字）|bool：登録があり解除したか|removed = unwatch_region(\"gate\")\nlist_regions|なし|list[str]：現在監視しているエリア名|names = list_regions()\n@プレイヤー・アイテム・得点\nplayer_name|なし|str：自分の名前|name = player_name()\nplayer_health|なし|float：現在の体力|hp = player_health()\nplayer_x|なし|float：X座標|x = player_x()\nplayer_y|なし|float：Y座標|y = player_y()\nplayer_z|なし|float：Z座標|z = player_z()\nis_sneaking|なし|bool：しゃがみ中か|sneaking = is_sneaking()\ngive_item|item_id: str; count: int = 1（1〜64）|int：コマンド成功数。失敗時はエラー|give_item(\"minecraft:apple\", 2)\nitem_count|item_id: str|int：インベントリ内の該当アイテム合計|apples = item_count(\"minecraft:apple\")\nset_health|value: float|bool：体力変更の成功可否|ok = set_health(10)|範囲外の値は0〜最大体力に収めます。\nheal|amount: float = 20（0以上）|bool：体力変更の成功可否|ok = heal(4)|上限は最大体力です。\napply_effect|effect: str; seconds: float = 10; level: int = 1（1〜10）|None：Effectオブジェクトは渡さない|apply_effect(\"speed\", seconds=5, level=1)\nclear_effect|effect: str|bool：効果を解除したか|removed = clear_effect(\"speed\")\nadd_experience|amount: int（pointsは0〜10000、levelsは-10000〜10000）; unit: str = \"points\"（\"points\" / \"levels\"）|int：コマンド成功数|add_experience(2, unit=\"levels\")\nadd_tag|tag: str（最大64文字）|bool：タグを追加できたか|added = add_tag(\"runner\")\nremove_tag|tag: str（最大64文字）|bool：タグを削除したか|removed = remove_tag(\"runner\")\nhas_tag|tag: str（最大64文字）|bool：タグを持つか|is_runner = has_tag(\"runner\")\nset_score|name: str = \"得点\"; value: float（必須）; scope: str = \"player\"（\"player\" / \"world\"）|None|set_score(\"race\", 10)|ゲームの /scoreboard ではなく、この実行の得点。nameを省く場合は value= で渡します。\nadd_score|name: str = \"得点\"; value: float（必須・負数可）; scope: str = \"player\"（\"player\" / \"world\"）|None|add_score(\"race\", 1)\nget_score|name: str = \"得点\"; scope: str = \"player\"（\"player\" / \"world\"）|float：現在値（未設定は0）|score = get_score(\"race\")\nreset_score|name: str = \"得点\"; scope: str = \"player\"（\"player\" / \"world\"）|None|reset_score(\"race\")\n@設定・イベント・外部API\nset_game_mode|mode: str（\"survival\" / \"creative\" / \"adventure\" / \"spectator\"）|int：コマンド成功数|set_game_mode(\"creative\")\nset_difficulty|difficulty: str（\"peaceful\" / \"easy\" / \"normal\" / \"hard\"）|int：コマンド成功数|set_difficulty(\"peaceful\")\nset_game_rule|rule: str（対応ルールのみ）; enabled: bool|int：コマンド成功数|set_game_rule(\"showCoordinates\", True)|keepInventory、doDaylightCycle、doWeatherCycle、doMobSpawning、mobGriefing、doFireTick、naturalRegeneration、pvp、showCoordinates。\non_event|name: str（イベント名）; 各イベントのフィルタはイベント表を参照|関数デコレーター。登録する関数に引数を書かない|@on_event(\"interval\", seconds=1)\\ndef pulse():\\n    pass|値は文字列や数値など直接指定。イベント内容は event_data() で取得します。\nevent_data|なし|dict：今のイベントのデータ。イベント外は空の辞書|data = event_data()|キーはイベント表を参照します。無いかもしれないキーは data.get(\"item\") で取得。\nrun_command|command: str（1行、最大1000文字。先頭 / は任意）|int：成功数。拒否時はエラー|n = run_command(\"title @s actionbar OK\")|1イベント中40回まで。結果の全文は取得しません。\ntry_command|command: str（1行、最大1000文字。先頭 / は任意）|dict：ok: bool、count: int、error: str または None|result = try_command(\"testfor @e[type=minecraft:pig,r=8]\")|ゲーム側の失敗を受け取る用途。PyWorldで未対応の命令や実行上限超過はエラー。\ncommand_names|なし|list[str]：転送対象のコマンド名|commands = command_names()\nscript_api|name: str（操作名）; options: dict = {}（操作固有の引数）|操作ごとに異なる。Script API操作表を参照|ticks = script_api(\"world.time_of_day\")|1イベント中96回まで。任意のJavaScriptや未登録操作は実行できません。\nscript_api_names|なし|list[str]：操作名の一覧|names = script_api_names()\n@ゲーム側のPython組み込み\nstr|value: 値|str|text = str(125)\nint|value: 数値、数値を表す文字列|int：小数部分を0側へ切り捨て|count = int(\"4\")\nfloat|value: 数値、数値を表す文字列|float|seconds = float(\"0.5\")\nbool|value: 値|bool|has_items = bool([1, 2])\nlen|value: str / list / dict|int|size = len([1, 2, 3])\nabs|value: 数値|float または int：絶対値|distance = abs(-3)\nmin|values: 数値のリスト、または1個以上の位置引数|float または int：最小値|lowest = min(4, 12, 1)\nmax|values: 数値のリスト、または1個以上の位置引数|float または int：最大値|highest = max([4, 12, 1])\nround|value: 数値|int：最も近い整数。同距離は偶数側|score = round(2.5)\nrange|stop、または start, stop, step=1。すべて整数、stepは0以外|list[int]：stopを含まない|steps = range(3, 0, -1)|キーワード引数は未対応。\nsum|items: 数値のコレクション; start: 数値 = 0|float または int：startを足した合計|total = sum([3, 4, 5])\nenumerate|items: コレクション; start: int = 0|list：番号と値の2要素の組|rows = enumerate([\"A\", \"B\"], start=1)\nsorted|items: コレクション; reverse: bool = False|list：並べ替えた新しいリスト|scores = sorted([3, 9, 5], reverse=True)\nrandom_int|start, end: int（-1000000〜1000000、start ≤ end）|int：両端を含む乱数|roll = random_int(1, 6)"
OPERATIONS = "world.players|なし|list[dict]：id、name、position、dimension（最大128人）|script_api(\"world.players\")\nworld.absolute_time|なし|int：ワールドの累積時刻（tick）|script_api(\"world.absolute_time\")\nworld.set_absolute_time|ticks: int（0〜2147483647）|None|script_api(\"world.set_absolute_time\", {\"ticks\": 24000})\nworld.day|なし|int：ワールドの日数|script_api(\"world.day\")\nworld.time_of_day|なし|int：その日の時刻（tick）|script_api(\"world.time_of_day\")\nworld.set_time_of_day|ticks: int（0〜23999）|None|script_api(\"world.set_time_of_day\", {\"ticks\": 6000})\nworld.weather|なし|str または None：現在の次元の天候。未対応環境はNone|script_api(\"world.weather\")\nworld.get_data|key: str|str / int / float / bool / None（未保存）|script_api(\"world.get_data\", {\"key\": \"race_best\"})\nworld.set_data|key: str; value: str / int / float / bool / None|None|script_api(\"world.set_data\", {\"key\": \"race_best\", \"value\": 123})|Noneは削除。PyWorld用の名前空間を使い、最大128キー、文字列512文字まで。\nworld.particle|type: str（名前空間付きID）; position: 座標 = [0,1,0]; coordinates: str = \"relative\"|None|script_api(\"world.particle\", {\"type\": \"minecraft:basic_flame_particle\"})\nworld.drop_item|type: str（名前空間付きID）; count: int = 1（1〜64）; position: 座標 = [0,0,1]; coordinates: str = \"relative\"|dict：生成したドロップのエンティティ情報|script_api(\"world.drop_item\", {\"type\": \"minecraft:apple\", \"count\": 2})\nplayer.get_data|key: str|str / int / float / bool / None（未保存）|script_api(\"player.get_data\", {\"key\": \"race_best\"})\nplayer.set_data|key: str; value: str / int / float / bool / None|None|script_api(\"player.set_data\", {\"key\": \"race_best\", \"value\": 123})|Noneは削除。自分専用データ。最大128キー、文字列512文字まで。\nplayer.block_hit|distance: int = 12（1〜64）|dict または None：type、position、face|script_api(\"player.block_hit\", {\"distance\": 8})\nplayer.entity_hits|distance: int = 12（1〜64）|list[dict]：entity、distance（最大32件）|script_api(\"player.entity_hits\")\nplayer.inventory|なし|list：各スロットに {type, count, name} または None|script_api(\"player.inventory\")\nplayer.inventory_slot|slot: int（0からスロット数−1まで）|dict または None：type、count、name|script_api(\"player.inventory_slot\", {\"slot\": 0})\nplayer.selected_slot|なし|int：現在のホットバー番号（0〜8）|script_api(\"player.selected_slot\")\nplayer.set_selected_slot|slot: int（0〜8）|None|script_api(\"player.set_selected_slot\", {\"slot\": 0})\nentity.query|radius: int = 16（1〜128）; limit: int = 32（1〜128）; type: str または None = None; tag: str または None = None|list[dict]：周辺エンティティの情報|script_api(\"entity.query\", {\"type\": \"minecraft:pig\", \"radius\": 8})\nentity.spawn|type: str（名前空間付きID）; position: 座標 = [0,0,2]; coordinates: str = \"relative\"|dict：エンティティ情報。idを保存して別の操作に渡せる|script_api(\"entity.spawn\", {\"type\": \"minecraft:pig\"})\nentity.read|id: str または None = None|dict：エンティティ情報|script_api(\"entity.read\")\nentity.velocity|id: str または None = None|list[float]：速度ベクトル [x,y,z]|script_api(\"entity.velocity\")\nentity.rotation|id: str または None = None|list[float]：ピッチ、ヨー|script_api(\"entity.rotation\")\nentity.view|id: str または None = None|list[float]：視線の方向 [x,y,z]|script_api(\"entity.view\")\nentity.effects|id: str または None = None|list[dict]：type、amplifier、duration（tick）|script_api(\"entity.effects\")\nentity.tags|id: str または None = None|list[str]：タグ名|script_api(\"entity.tags\")\nentity.add_tag|tag: str（最大64文字）; id: str または None = None|bool：追加したか|script_api(\"entity.add_tag\", {\"tag\": \"runner\"})\nentity.remove_tag|tag: str（最大64文字）; id: str または None = None|bool：削除したか|script_api(\"entity.remove_tag\", {\"tag\": \"runner\"})\nentity.impulse|vector: [x,y,z]（各軸-16〜16）; id: str または None = None|None|script_api(\"entity.impulse\", {\"vector\": [0, 0.3, 0]})\nentity.clear_velocity|id: str または None = None|None|script_api(\"entity.clear_velocity\")\nentity.damage|amount: int（1〜200）; id: str または None = None|bool：ダメージを適用できたか|script_api(\"entity.damage\", {\"amount\": 1})|この例は自分にダメージを与えます。\nentity.remove|id: str（同じ次元の非プレイヤー）|None|script_api(\"entity.remove\", {\"id\": mob_id})|mob_idは entity.spawn の戻り値 [\"id\"] などから取得。自分は削除できません。\nentity.trigger_event|id: str（同じ次元の非プレイヤー）; event: str（対象が対応する名前空間付きID）|None|script_api(\"entity.trigger_event\", {\"id\": mob_id, \"event\": \"example:activate\"})|mob_idとイベント名は使用するビヘイビアーパックに合わせます。\nentity.teleport|position: [x,y,z]（必須）; id: str または None = None; coordinates: str = \"relative\"; dimension: str または None = None|bool：移動できたか|script_api(\"entity.teleport\", {\"position\": [0, 2, 0]})|次元を指定するなら coordinates=\"absolute\"。相対座標は対象Mobではなく接続プレイヤー基準。\nentity.movement|id: str または None = None|dict：grounded、in_water、falling、sprinting、sneaking（利用できない値はNone）|script_api(\"entity.movement\")\nentity.name_tag|id: str または None = None|str または None：表示名札|script_api(\"entity.name_tag\")\nentity.set_name_tag|id: str（同じ次元の非プレイヤー）; text: str（最大64文字）|None|script_api(\"entity.set_name_tag\", {\"id\": mob_id, \"text\": \"練習用\"})|mob_idは entity.spawn の結果 [\"id\"] などから取得。\nblock.read|position: [x,y,z] = [0,-1,0]; coordinates: str = \"relative\"|dict または None：type、position、states|script_api(\"block.read\")\nblock.set|type: str（名前空間付きID）; position: [x,y,z]（必須）; coordinates: str = \"relative\"; states: dict = {}|None|script_api(\"block.set\", {\"position\": [0, 0, 3], \"type\": \"minecraft:oak_log\", \"states\": {\"pillar_axis\": \"x\"}})|既存ブロックを置き換えます。状態名はブロックごとに異なります。\nplayer.equipment|なし|dict：mainhand / offhand / head / chest / legs / feet。各項目は {type, count, name} または None|script_api(\"player.equipment\")\nplayer.equipment_slot|slot: str（\"mainhand\" / \"offhand\" / \"head\" / \"chest\" / \"legs\" / \"feet\"）|dict または None：type、count、name|script_api(\"player.equipment_slot\", {\"slot\": \"mainhand\"})\nplayer.set_equipment_slot|slot: str（装備スロット名）; type: str または None（必須）; count: int = 1（1〜64かつ最大スタック数以下）; replace: bool = True|bool：Minecraftが装備できたか|script_api(\"player.set_equipment_slot\", {\"slot\": \"head\", \"type\": \"minecraft:iron_helmet\"})|既定は空きスロットのみ。装備解除は type=None と replace=True。装備条件はMinecraftが判定。mainhandは選択中のホットバースロットです。\nplayer.set_inventory_slot|slot: int（0からインベントリのスロット数−1）; type: str または None（必須）; count: int = 1（1〜64かつ最大スタック数以下）; replace: bool = True|dict または None：置いたアイテムの情報|script_api(\"player.set_inventory_slot\", {\"slot\": 0, \"type\": \"minecraft:apple\", \"count\": 3})|対象スロットが埋まっている場合は既定でエラー。空にするには type=None と replace=True。\nplayer.has_item|type: str（名前空間付きID）; count: int = 1（1〜2304）|bool：持ち物に必要数あるか|script_api(\"player.has_item\", {\"type\": \"minecraft:apple\", \"count\": 3})|通常インベントリとホットバーが対象。防具・オフハンドは含みません。\nplayer.consume_item|type: str（名前空間付きID）; count: int = 1（1〜2304）|dict：ok、removed、remaining。足りなければ未変更・removed=0|script_api(\"player.consume_item\", {\"type\": \"minecraft:apple\", \"count\": 3})|通常インベントリとホットバーだけを番号順に確認します。残ったスタックのアイテム情報を保持。\nscoreboard.create|objective: str（pyw_ で始まる5〜16文字。小文字英数字と _ のみ）; display_name: str または None = None（省略時はID、最大64文字）|bool：新規作成したか|script_api(\"scoreboard.create\", {\"objective\": \"pyw_race\", \"display_name\": \"レース得点\"})|同じIDがあれば変更せずFalse。表示欄は自動では切り替えません。\nscoreboard.get|objective: str（pyw_ で始まるID）|int または None：接続プレイヤーの得点。未作成・未記録はNone|script_api(\"scoreboard.get\", {\"objective\": \"pyw_race\"})|0点と未記録を区別します。\nscoreboard.set|objective: str（作成済み）; value: int（32ビット符号付き整数）|int：設定後の得点|script_api(\"scoreboard.set\", {\"objective\": \"pyw_race\", \"value\": 10})|接続プレイヤーのみ。ワールドに保存されます。\nscoreboard.add|objective: str（作成済み）; value: int（32ビット符号付き整数。負数可）|int：加算後の得点|script_api(\"scoreboard.add\", {\"objective\": \"pyw_race\", \"value\": 2})|未記録なら0から。合計が範囲外なら変更せずエラー。"
EVENTS_TEXT = "run|なし|「マイクラで実行」から開始した時|kind, dimension\nrun_join|なし|runとjoinの両方に登録する別名|kind, dimension（kindはrunかjoin）\njoin|なし|実行中に接続対象が初回スポーンした時|kind, dimension\nrespawn|なし|接続対象が復活した時|kind, dimension\nbreak|block: str（minecraft: から始まるID、省略なら全種）|ブロックを壊した時|block（壊す前のID）, position, x, y, z, dimension, item（あれば）\nplace|block: str（省略なら全種）|ブロックを置いた時|block, position, x, y, z, dimension, item（あれば）\ninteract_block|block: str（省略なら全種）|ブロックを操作した時|block, position, x, y, z, dimension, item（あれば）\ninterval|seconds: float = 1（0.05〜3600）|間隔が来た時。重い処理中は溜まった分を繰り返さない|kind, tick, dimension\nkill|なし|モンスターを倒した時|kind, mob, dimension\nmob_kill|mob: str = \"monsters\"（\"all\" またはエンティティIDでも可）|指定範囲のMobを倒した時|kind, mob, dimension\nhurt|なし|自分の体力が減った時|kind, damage, health, dimension\nitem_use|item: str = \"minecraft:snowball\"|アイテムを使用した時|kind, item, dimension\nbutton|x: int = 0; y: int = 0; z: int = 0; dimension: str = \"overworld\"（minecraft: を付けない）|指定座標のボタンを押した時|kind, block, position, x, y, z, dimension\nenter_region|region: str（監視エリア名、省略で全件）|監視エリアへ外から入った時|kind, region, position, dimension, region_dimension\nleave_region|region: str（監視エリア名、省略で全件）|監視エリアの内側から出た時|kind, region, position, dimension, region_dimension\ninteract_entity|entity_type: str（エンティティID、省略なら全種）|エンティティを操作した時|kind, entity_id, entity_type, item, dimension\ndimension_change|なし|別の次元へ移動した時|kind, from_dimension, to_dimension, from_position, to_position, dimension\nscript_event|event_id: str（名前空間付きID、省略なら全件）|接続者発のカスタムイベントを受け取った時|kind, event_id, message, dimension"

from html import escape as h
from pathlib import Path
import re
from compiler import ACTIONS, VALUES, EVENTS, compile_script
from editor_reference import REFERENCES

ROOT = Path(__file__).resolve().parent

def rows(data):
    category = ""
    for raw in data.strip().splitlines():
        if raw.startswith("@"):
            category = raw[1:]
        else:
            fields = raw.split("|")
            yield category, fields

def link(name, prefix="fn"):
    return f'<a href="#{prefix}-{h(name)}"><code>{h(name)}</code></a>'

def heading(kind, name, signature, summary, params, returns, example, note=""):
    details = "<ul>"+"".join(f"<li>{h(arg.strip())}</li>" for arg in params.split(";"))+"</ul>"
    return f'''<article id="{kind}-{h(name)}" data-topic class="entry">
<h3><a href="#{kind}-{h(name)}">{h(name)}</a></h3>
<pre class="signature"><code>{h(signature)}</code></pre>
<p>{h(summary)}</p>
<dl><dt>引数</dt><dd>{details}</dd><dt>戻り値</dt><dd>{h(returns)}</dd></dl>
<h4>使用例</h4><pre><code>{h(example)}</code></pre>
{f'<p class="note">{h(note)}</p>' if note else ""}
</article>'''

def render(function_data, operation_data, event_data):
    functions, operations, event_specs = list(rows(function_data)), list(rows(operation_data)), list(rows(event_data))
    fn_names = {fields[0] for _,fields in functions}
    operation_names={fields[0] for _,fields in operations}
    events={fields[0] for _,fields in event_specs}
    assert len(functions)==len(fn_names) and fn_names==ACTIONS|VALUES|{"on_event"}
    assert len(operations)==len(operation_names) and operation_names=={k for k in REFERENCES if re.fullmatch(r"[a-z_]+\.[a-z_]+",k)}
    assert len(event_specs)==len(events) and events==EVENTS
    groups={}
    for c,(name,args,out,example,*notes) in functions:
        native="ゲーム側のPython組み込み" in c
        dry=example.replace(r"\n","\n")
        sample=("" if native else f"from pyworld import {name}\n\n")+dry
        compile_script(sample)
        signature,desc,_=REFERENCES[name]
        if name in ("set_score","add_score"):signature=f'{name}(name, value, scope="player") / {name}(value=...)'
        if name=="on_event":signature='@on_event(name, ...)\ndef handler(): ...'
        if name=="range":signature="range(stop) / range(start, stop, step=1)"
        groups.setdefault(c,[]).append((name,heading("fn",name,signature,desc,args,out,sample,*notes)))

    api_groups={}
    for _,(name,args,out,call,*notes) in operations:
        lines="from pyworld import script_api\n\n"
        if "mob_id" in call:
            lines+='mob = script_api("entity.spawn", {"type": "minecraft:pig"})\nmob_id = mob["id"]\n'
        if name in {"scoreboard.set", "scoreboard.add"}:
            lines += 'script_api("scoreboard.create", {"objective": "pyw_race"})\n'
        sample=lines+"result = "+call
        compile_script(sample)
        signature=f'script_api("{name}")' if args=="なし" else f'script_api("{name}", options)'
        api_groups.setdefault(name.split(".")[0],[]).append((name,heading("api",name,signature,"",args,out,sample,*notes)))

    event_entries=[]
    for _,(name,args,when,keys) in event_specs:
        spec={"interval":', seconds=1',"item_use":', item="minecraft:snowball"',
              "enter_region":', region="gate"',"leave_region":', region="gate"',
              "button":', x=0, y=64, z=0, dimension="overworld"'}.get(name,"")
        sample=f'from pyworld import on_event, event_data, chat\n\n@on_event("{name}"{spec})\ndef handle():\n    data = event_data()\n    chat(str(data))'
        if name in {"enter_region","leave_region"}:
            sample='from pyworld import watch_region\nwatch_region("gate", [0,0,3], [1,2,4], coordinates="relative")\n\n'+sample
        compile_script(sample)
        event_entries.append((name,heading("ev",name,f'@on_event("{name}"{spec})',when,args,f"コールバックに直接値を渡しません。event_data() のキー: {keys}",sample)))

    categories=[]
    sections=[]
    for prefix,data in (("fn",groups),("api",api_groups),("ev",{"ゲームイベント":event_entries})):
        for number,(category,entries) in enumerate(data.items(),1):
            idx=f"{prefix}-section-{number}"
            names=" ".join(link(n,prefix) for n,_ in entries)
            categories.append(f'<li><b><a href="#{idx}">{h(category)}</a></b><div>{names}</div></li>')
            sections.append(f'<section class="reference-group" aria-label="{h(category)}"><h2 id="{idx}">{h(category)}</h2>'+"".join(body for _,body in entries)+"</section>")
    command_names=sorted(name for name in REFERENCES if name.startswith("/"))
    assert len(command_names)==71
    html="""<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PyWorld Bridge APIリファレンス</title>
<style>
:root{color-scheme:light} body{font:16px/1.65 system-ui,sans-serif;color:#17212c;background:#fff;max-width:1050px;margin:auto;padding:24px 18px} a{color:#124c85} h1,h2,h3,h4{line-height:1.3} h1,h2{color:#17344d}
h3{margin:0 0 .65rem} h3 a{text-decoration:none} h4,dt{font-weight:650;margin:12px 0 3px} dd{margin:0 0 6px}
code,pre{font-family:Consolas,monospace} pre{overflow:auto;padding:10px 14px;border-radius:4px;background:#f2f5f8} .signature{background:#eaf1f7;margin:0 0 8px} .note{padding:.55rem .8rem;border-left:3px solid #8a641f;background:#fff8eb}
.index{list-style:none;margin:0;padding:0}.index li{padding:7px 0;border-bottom:1px solid #e3e9ef}.index div{display:flex;gap:4px 10px;flex-wrap:wrap}.entry{border:1px solid #d6dfe8;border-radius:6px;margin:12px 0 16px;padding:16px} ul{margin:0;padding-left:20px} [hidden]{display:none!important} .search{position:sticky;top:0;background:white;padding:8px 0 12px;border-bottom:1px solid #d6dfe8;z-index:1}.search input{font:inherit;display:block;box-sizing:border-box;width:100%;margin-top:5px;padding:8px}.entry,h2{scroll-margin-top:105px} .entry:target{outline:2px solid #3378b0} a:focus-visible,input:focus-visible{outline:2px solid #255d91;outline-offset:2px}
</style></head><body><main>
<h1>PyWorld Bridge APIリファレンス</h1>
<p><strong>Minecraftの非公式ツールです。Mojang・Microsoftによる承認・提携はありません。</strong> 配布者：yano88888。 製品に関する連絡・不具合報告：<a href="https://github.com/yano88888/pyworld-bridge-independent/issues">GitHub Issues</a>（公開）。</p>
<p>独立版パック0.4.7。これは書き方の講座ではなく、マイクラ実行用の関数・引数・返り値を調べる辞書です。<a href="USER_GUIDE.html">開発ガイドに戻る</a></p>
<section id="run-lifecycle" aria-labelledby="run-lifecycle-title">
<h2 id="run-lifecycle-title">実行・停止・再実行</h2>
<p>この節はエディタの操作の説明です。Pythonから停止や再接続を呼び出す関数ではありません。</p>
<dl>
<dt>送信済み・開始待ち</dt><dd>コードを送っただけでは、ゲーム内の処理はまだ始まりません。マイクラに戻るか、「今すぐ開始」を押すと開始します。</dd>
<dt>待機中（wait）／イベント待ち／完了</dt><dd>0.4.7パックでは <code>wait()</code> の待機と、登録済みイベントの待受を区別します。待受もなく処理が終わると「完了・接続は維持」と表示します。短い状態は表示されないことがあります。ゲーム側の応答が途切れた場合は、コードの待機とは別に案内します。</dd>
<dt>実行エラー</dt><dd>行と原因の種類をエディタの「問題」欄に表示します。ゲーム側のメッセージ全文はマイクラのチャットで確認します。</dd>
<dt>実行を停止</dt><dd>実行中の処理や登録したイベントを止め、接続は残します。応答待ち中にボタンが有効なら停止を予約できます。ゲームが応答し、「停止済み・接続は維持」と出るまでは停止確認前です。通信が復帰しても、失敗した送信や開始を自動でやり直しません。</dd>
<dt>同じ接続で再実行</dt><dd>停止確認後、エディタでコードを書き換え、「マイクラで実行」で送り直します。前回のPython変数・一時スコア・イベント登録は引き継ぎません。すでに置いたブロックやワールドのスコアボードは停止だけでは元に戻りません。</dd>
</dl>
<p><a href="USER_GUIDE.html#run">操作順を開発ガイドで見る</a></p>
</section>
<div class="search"><label for="filter">名前や用途で検索</label><input id="filter" type="search" placeholder="例: build_shape、名札、world、ブロック"><small id="matches" aria-live="polite"></small></div>
<p><b>共通の読み方：</b>「=」に続く値は初期値。座標は [X, Y, Z] で <code>relative</code> が自分の位置基準、<code>absolute</code> がワールド基準。建築範囲は必要なチャンクが読み込まれていなければ変更しませんが、実行中に状態が変わると部分的に残る場合があります。</p>
<p><b>エンティティ：</b>辞書の基本形は <code>{"id": str, "type": str, "position": [x,y,z], "dimension": str}</code>。対象省略可の操作は id=None が自分。同じ次元の非プレイヤーをIDで指定できます。保存キーは半角英数字と <code>_.:-</code> の1〜48文字。</p>
<p><b>動作条件：</b>ゲームの版・権限・パックに依存します。ゲーム内で使う例は専用のテストワールドで。実機で全項目の動作を保証するものではありません。</p>
<details open><summary>カテゴリ別の索引</summary><ul id="index" class="index">"""
    html+="".join(categories)+"</ul></details>"+"".join(sections)
    html+='<section><h2 id="bedrock-commands">統合版チャットコマンド（転送対象）</h2><p>以下の名称を '+link("run_command")+' または '+link("try_command")+' へ1行で渡せます。個々のコマンド構文は <a href="https://learn.microsoft.com/ja-jp/minecraft/creator/commands/commands/?view=minecraft-bedrock-stable">Microsoft Learnのコマンドリファレンス</a>へ。別名、実験的設定、サーバー用途の違いもあります。</p><p>'+" ／ ".join(f"<code>{h(n)}</code>" for n in command_names)+"</p></section>"
    html+= """</main><script>
const field=document.querySelector("#filter");
const entries=[...document.querySelectorAll("[data-topic]")];
const index=[...document.querySelectorAll("ul#index div a")];
const groups=[...document.querySelectorAll(".reference-group")];
const label=document.querySelector("#matches");
const lookup=new Map(entries.map(entry=>[entry.id,entry]));
function filter() {
  const words=field.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);
  for (const entry of entries) entry.hidden=!words.every(w=>entry.textContent.toLowerCase().includes(w));
  for (const group of groups) group.hidden=![...group.querySelectorAll("[data-topic]")].some(entry=>!entry.hidden);
  for (const a of index) a.hidden=lookup.get(a.hash.slice(1)).hidden;
  for (const li of document.querySelectorAll("#index li")) li.hidden=![...li.querySelectorAll("div a")].some(a=>!a.hidden);
  const shown=entries.filter(entry=>!entry.hidden).length;
  label.textContent=shown ? shown+"件" : "一致する項目がありません";
}
field.addEventListener("input",filter);
window.addEventListener("hashchange",()=>{
  const hit=lookup.get(location.hash.slice(1));
  if(hit?.hidden){field.value="";filter();hit.scrollIntoView();}
});
filter();
</script></body></html>"""
    return html

if __name__=="__main__":
    page=render(FUNCTIONS, OPERATIONS, EVENTS_TEXT)
    (ROOT/"API_REFERENCE.html").write_text(page,encoding="utf-8",newline="\n")
    print("Verified 71 functions, 50 operations, 18 events and their Python snippets.")
