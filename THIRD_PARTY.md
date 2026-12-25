# PyWorld Bridge：権利と配布

対象：PyWorld Bridge 1.0.0（エディタ・実行パック）。2026-12-25 に配布候補の内容を確認。これは権利関係の整理であり、商標調査完了や第三者の権利非侵害を保証するものではありません。

## 配布物と権利の区分

| 対象 | 現在の扱い |
|---|---|
| PyWorldのエディタ、変換器、通信コード、実行パック、同梱サンプル、説明書 | 自作部分は [MIT](LICENSE)（名義：yano88888）。利用・改変・再配布が可能。Minecraftの名称・素材や第三者ライブラリへはこのライセンスを付与しない。 |
| ws 8.23.4 | MIT。[上流のライセンス](https://github.com/websockets/ws/blob/8.23.4/LICENSE)。著作権・許諾通知を [licenses/ws-LICENSE.txt](licenses/ws-LICENSE.txt) に保持。正式版ZIPには、npmの固定ハッシュと一致する配布物から実行に必要なwsと上流ライセンスを同梱。オプションの追加モジュールは同梱しない。GitHubのソースから準備するときだけ Setup.cmd で npm から取得する。 |
| Python／Tcl/Tk、Node.js、Minecraft、`@minecraft/server` | 各利用者の環境で使用する。再配布物には本体やモジュールの実装、SDKを同梱しない。Script APIはビヘイビアーパックからゲーム内の公開APIを呼ぶ。 |
| フォント・ゲーム内素材 | Windowsの既存フォントやマイクラ内のブロック・サウンドを参照する。フォントファイル、ゲームのロゴ・テクスチャ・音声素材は配布物に含めない。 |
| ローカルLLM | 選択したサービスのAPIへ接続する機能だけ。モデル本体・重みは含めない。個別モデル・サーバー・生成内容の利用条件は別途確認する。OpenAIとの提携・承認を示さない。 |

## MakeCode・旧版との切り分け

- 配布候補のZIPと内部の .mcpack（4ファイル）を展開して確認。MakeCode・Blocklyのライブラリ、ロゴ、教材、旧LMSや旧Block Studioのパックは含まれていない。
- 配布対象のPython／JavaScript 22ファイルを、ローカルで確認できた旧LMS・旧Block Studioのコード107ファイルと比較した。この範囲で長い連続一致（65トークン以上）は見つからなかった。短い断片や未比較の履歴まで調査したという意味ではない。
- ゲームとの連携方式や操作が似ているだけで、MakeCodeのコードを使っているとは判断しない。同時に、同梱物に依存がないことだけで、名称・出所の権利関係すべてをクリアしたとは扱わない。

## 公開する時の確認

1. 公開対象は `build.py` が列挙する配布物を基準に選ぶ。作業フォルダ一式は公開しない。試作の `embedded-editor`、`normal-world-ui`、`studio-editor`、旧配布物、予備ファイル、プレイデータ、設定、ログ、録画は対象外。
2. 主名称は「PyWorld Bridge」。Minecraftは対応環境の説明だけに用い、ロゴや公式風のデザインを使わない。README・配布ページ・動画の説明欄などで「Minecraftの非公式ツールです。Mojang・Microsoftによる承認・提携はありません」と明示する。[Minecraft利用ガイドライン](https://www.minecraft.net/en-us/usage-guidelines)
3. 配布するのは自分のツールとビヘイビアーパックのみ。Minecraft本体・改変済みゲーム・ゲーム素材は同梱しない。無償であっても公開には利用ガイドラインが適用される。公開時は製品名、配布者（yano88888）と連絡先を明示する。製品に関する連絡・不具合報告は [GitHub Issues](https://github.com/yano88888/pyworld-bridge-independent/issues)。公式ガイドラインは GitHub Issues の可否を名指ししていない。有料化や制限付き配布に変える前には公式条件を再確認する。[Minecraft EULA](https://www.minecraft.net/en-us/eula)
4. 紹介動画は独自のコードと動作が主題。公開するなら非公式表記を添え、ゲーム音楽・BGM・他者素材を後付けする場合は別途権利を確認する。動画の収益化を行う場合は、全編無料視聴や独自コンテンツなどの条件も確認する。[Minecraft利用ガイドライン](https://www.minecraft.net/en-us/usage-guidelines)
5. 自作部分に付けたMITは無料配布の方針とは別。MITは受取側の商用利用も許すが、第三者素材やMinecraft側の条件は別途適用される。「PyWorld Bridge」の正式な商標クリアランスは未実施。[GitHubのライセンス案内](https://docs.github.com/ja/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
