# 統合版コマンドと Script API（0.4.7）

## 実行・停止・再実行

- 「マイクラで実行」はコードを送信します。開始待ちでは未実行です。マイクラに戻るか、「今すぐ開始」で実行します。
- 「実行を停止」は接続を残します。ゲームの応答待ち中に停止ボタンが有効なら予約できます。「停止済み・接続は維持」が停止確認です。応答が戻っても失敗した操作は自動で再実行しません。
- 同じ接続のままコードを書き換えて再実行できます。前回のPython変数やイベント登録は引き継がず、すでに行ったワールドの変更は停止だけでは巻き戻りません。
- 画面上の操作は [開発ガイド](USER_GUIDE.html#run)、関数の引数・用例は [APIリファレンス](API_REFERENCE.html#run-lifecycle) を参照してください。

## コマンド

run_command(command) にチャット用コマンドを1行で渡します（先頭の / は省略可）。成功数を整数で返し、ゲームが拒否した場合は実行エラーになります。条件分岐や失敗時の処理には try_command(command) を使います。結果は ok、count、error の辞書です。Minecraft側が成功数0を返した場合は ok=False になります。チャットに表示されるコマンド出力の全文を取得するAPIではありません。構文・チート設定・利用条件はMinecraft側が判定します。1イベント40回まで。

command_names() に含まれるのは以下の71コマンド名（別名を含む）です。実機で全コマンドを動かした結果ではなく、ランタイムの転送対象一覧です。

    aimassist alwaysday camera camerashake clear clearspawnpoint clone controlscheme
    damage daylock dialogue difficulty effect enchant event execute experience fill fog
    function gamemode gamerule gametest give help hud inputpermission kill list locate
    loot me mobevent msg music packstack particle place playanimation playsound recipe
    replaceitem ride say schedule scoreboard scriptevent setblock setmaxplayers
    setworldspawn spawnpoint spreadplayers stopsound structure summon tag teleport tell
    tellraw testfor testforblock testforblocks tickingarea time title titleraw
    toggledownfall tp w weather xp

サーバー管理・管理権限付与・接続切替・内部のデバッグやリロード等は対象外です。execute でネストしたコマンドにも同じルールが適用されます。新形式の execute 構文（as / at / in / positioned / rotated / facing / align / anchored / if・unless entity, score, block, blocks）に対応します。接続用 pworld_ind と pworldind: は直接操作できません。function / schedule は自分の信頼できるパックに入れた関数だけを指定してください。その関数ファイルの中身はPyWorldでは検査しません。GameTest、NPC、ミュージックなど、ワールドの設定・パック・バージョンに依存するものがあります。

## Script API の操作名

script_api("操作名", {"引数名": 値}) の形です。引数がなければ辞書は省略できます。script_api_names() で実装済みの操作名を一覧取得できます。返り値はPythonの値や辞書・リストで、JavaScriptの生オブジェクトは渡しません。1イベント96回まで。未対応メソッドの自動呼び出しや、任意JavaScriptの実行機能ではありません。

| 操作名 | 主な引数と内容 |
|---|---|
| world.players | 引数なし。参加者の id / name / position / dimension |
| world.absolute_time / world.set_absolute_time | ワールドの時刻（後者は ticks） |
| world.time_of_day / world.set_time_of_day | 時刻の取得・設定。設定は ticks（0〜23999）。 |
| entity.movement | 任意で id。grounded / in_water / falling / sprinting / sneaking。利用できない項目は None。 |
| entity.name_tag / entity.set_name_tag | 読み取り時は id を省略可。設定は同じ次元の非プレイヤーの id と text（64文字以内）。 |
| world.day / world.weather | 現在の日数 / 自分の次元の天候（読み取り非対応のAPI版ではNone。天候変更には weather コマンドを使用可） |
| world.get_data / world.set_data | key と、書き込み時の value。ワールド保存データ |
| player.get_data / player.set_data | 自分の保存データ。key と value |
| entity.query | 任意で radius / limit / type / tag。近くのエンティティ情報 |
| entity.spawn | type、任意で position / coordinates。生成後の id 等を返す |
| entity.read / entity.rotation / entity.velocity / entity.view | 任意で id。座標、向き、速度、視線 |
| entity.effects / entity.tags | 任意で id。効果 / タグ一覧 |
| entity.add_tag / entity.remove_tag | tag、任意で id |
| entity.damage / entity.impulse / entity.clear_velocity | amount または vector、任意で id |
| entity.remove / entity.trigger_event | id。後者は event の名前空間つきIDも必要 |
| entity.teleport | position、任意で id / coordinates / dimension。次元を指定するなら絶対座標 |
| player.block_hit / player.entity_hits | 任意で distance。視線が当たった位置や対象 |
| player.inventory / player.inventory_slot | インベントリ全体 / 指定 slot。空きは None |
| player.equipment / player.equipment_slot | 装備一式、または slot で部位指定。 |
| player.set_equipment_slot / player.set_inventory_slot | slot、type、任意で count / replace。空きが既定。type=None + replace=True で解除・空にする。 |
| scoreboard.create / scoreboard.get | pyw_ で始まるIDで作成・取得。作成済みでは表示名もスコアも変更しない。未記録は None。 |
| scoreboard.set / scoreboard.add | 作成済み objective と value（符号付き32ビット整数）。接続プレイヤーのみ。加算前の未記録は0。 |
| player.has_item / player.consume_item | type と任意の count。通常インベントリとホットバーのみ。consume は不足時に一切減らさず {ok, removed, remaining} を返す。 |
| player.selected_slot / player.set_selected_slot | ホットバーの選択位置（後者は slot、0〜8） |
| world.particle / world.drop_item | type、任意で position / coordinates。アイテムは count も指定可 |
| block.read / block.set | position、任意で coordinates。書き込みは type と任意で states 辞書。読み取りは type / position / states |

座標は [x,y,z]、coordinates は相対 relative（標準）か絶対 absolute。id を省略した操作は自分を対象にします。idを使う一部の操作は、自分か同じ次元の非プレイヤーに限ります。ほかのプレイヤーは world.players で参照できますが、このAPI経由では操作できません。type や event は minecraft:stone のような名前空間つきIDを指定します。保存データはPyWorld専用の接頭辞を付けて管理し、Noneで削除します。数値・真偽値・短い文字列に対応。ワールドやプレイヤーに保存するので再起動をまたぐ用途に使えます。

## 追加イベント

- interact_entity：プレイヤーがエンティティを操作したとき。entity_type= で絞れます。event_data() は entity_id / entity_type / item。
- dimension_change：次元が切り替わったとき。from_dimension / to_dimension / from_position / to_position。
- script_event：接続した本人が発信元のカスタムイベント。event_id= で絞れます。event_data() は event_id / message。

パックは安定版 @minecraft/server 2.0.0 を指定しています。上記は模擬環境での検証であり、機能ごとの実機利用にはワールド設定・Minecraftの版・利用中のパックが影響します。プレビュー専用API・サーバー専用モジュール・ツールの権限外の操作は含めていません。

公式リファレンス: [統合版のコマンド](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands?view=minecraft-bedrock-stable) / [execute](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands/execute?view=minecraft-bedrock-stable) / [Script API](https://learn.microsoft.com/en-us/minecraft/creator/scriptapi/minecraft/server/minecraft-server)

[装備スロット](https://learn.microsoft.com/en-us/minecraft/creator/scriptapi/minecraft/server/equipmentslot?view=minecraft-bedrock-stable) ／ [インベントリの Container](https://learn.microsoft.com/en-us/minecraft/creator/scriptapi/minecraft/server/container?view=minecraft-bedrock-stable) ／ [ItemStack](https://learn.microsoft.com/en-us/minecraft/creator/scriptapi/minecraft/server/itemstack?view=minecraft-bedrock-stable)
