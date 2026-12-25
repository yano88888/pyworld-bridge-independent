# PyWorld Bridge 対応表（パック0.4.7）

| 区分 | 現状 | 確認方法 |
|---|---|---|
| 統合版ゲームコマンド | 71名（別名を含む）。Microsoft Learnの公式コマンド表と突き合わせ済み。 | エディタの命令一覧、またはゲーム実行の command_names()。転送対象と、ワールドで実際に成功することは別。 |
| 専用 Script API | 50操作。0.4.4でMinecraftのスコアボードに自分の得点を記録・取得・加算できるようになりました。 | script_api_names() と同梱の引数表。安定版 @minecraft/server 2.0.0 を利用。 |
| 条件付き | 例：gametest、NPC、パック内function、プレイヤーやワールドに必要な権限、対象チャンクの読み込み。 | ワールド設定、版、対象パックごとに確認。プレビューを前提にしない。 |
| おまけ：ローカルLLM | OpenAI互換のローカルAPIで生成・修正案を試せます。 | 模擬APIで確認済み。実モデル別の動作は未確認。 |
| おまけ：マルチプレイ | 同じワールドでの試用。接続は一度に1人で、プレイヤー操作イベントは接続者が対象。 | 複数人の実機は未確認。ゲストからの実行、Realms・専用サーバーは保証外。 |
| 対象外 | 接続変更・サーバー管理・OP権限・開発デバッグ・ストア起動。Java版命令、任意JavaScript、生のScript APIオブジェクト。 | サーバー管理コマンドは名前だけでなく execute 内でも拒否。 |
| これから増やすもの | 既存の安定APIを優先。建築範囲の事前検査、エフェクトの計測、ワールドのスコアボードを操作する専用APIなどは仕様整理と実機検証後。 | 非公開のテストワールドで戻り値、未対応、権限、失敗時の復元を分けて確認。 |
| 既存の実機結果 | 0.4.1パック単体はWindows統合版で8ケースを確認済み。 | 0.4.4の新操作、エディタ接続からの通し、実機の遅延は別途確認が必要。 |

- コマンドの完全互換を保証する一覧ではありません。個々のサブコマンド、引数、エディション差は [Microsoft Learnのコマンド一覧](https://learn.microsoft.com/ja-jp/minecraft/creator/commands/commands/?view=minecraft-bedrock-stable) とゲーム側の仕様に従います。
- 対象外の代表名: allowlist, changesetting, connect, deop, kick, op, permission, project, reload, reloadconfig, reloadpacketlimitconfig, save, script, sendshowstoreoffer, stop, transfer, wsserver。
- [Entityの公式API](https://learn.microsoft.com/ja-jp/minecraft/creator/scriptapi/minecraft/server/entity?view=minecraft-bedrock-stable) ／ [各引数と返り値](COMMANDS_AND_API.md)

- 0.4.6の実行行表示はWindows統合版で確認済み。既存QAワールドで、奇数・偶数の分岐と待機行の緑表示を確認。複数人環境と全命令の実機動作は未検証。
