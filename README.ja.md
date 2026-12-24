# HEMS Echonet Lite Enhanced

[@lanpili](https://github.com/lanpili) が独自に保守する非公式の拡張版です。[Sayurin 氏のオリジナル版 v0.9.3](https://github.com/sayurin/hems_echonet_lite/tree/v0.9.3) をベースに、IPv4 アドレスの指定、機器ごとの再接続、復旧用 IP アドレスの登録、簡体字中国語の表示に対応しました。原著作権は © 2026 Sayurin、ライセンスは [MIT](LICENSE) です。

**オリジナル版と同じ `echonet_lite` を使用するため、併用できません。** 切り替える前に必ずバックアップを取り、既存の設定エントリーは残してください。手動で導入する場合は、Home Assistant を停止してから [正式版 v0.10.0](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.10.0) の `echonet_lite.zip` を展開し、`/config/custom_components/echonet_lite/` の中身を丸ごと入れ替えてから再起動してください。古いファイルへの上書きは避けてください。

[![HACS](https://img.shields.io/badge/HACS-Custom-blue)](https://hacs.xyz/)
[![Quality Scale](https://img.shields.io/github/manifest-json/quality_scale/lanpili/hems_echonet_lite?filename=custom_components/echonet_lite/manifest.json&label=quality+scale&color=mediumpurple)](https://www.home-assistant.io/docs/quality_scale/)
[![License](https://img.shields.io/github/license/lanpili/hems_echonet_lite)](https://github.com/lanpili/hems_echonet_lite/blob/main/LICENSE)
[![Version](https://img.shields.io/github/v/release/lanpili/hems_echonet_lite)](https://github.com/lanpili/hems_echonet_lite/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/lanpili/hems_echonet_lite/latest/total)](https://github.com/lanpili/hems_echonet_lite/releases/latest)
[![Stars](https://img.shields.io/github/stars/lanpili/hems_echonet_lite?style=flat&color=gold)](https://github.com/lanpili/hems_echonet_lite)
[![Sponsor](https://img.shields.io/github/sponsors/sayurin?color=darksalmon)](https://github.com/sponsors/sayurin)

[English](README.md)

[pyhems](https://github.com/sayurin/pyhems) を使用した Home Assistant 向け ECHONET Lite インテグレーションです。UDP マルチキャストを介してローカルネットワーク上の ECHONET Lite 対応機器と通信します。クラウド不要、アカウント不要、API キー不要です。

## ダイキン拡張制御

- 型番を取得できる単体接続の DSIOT 機器で、データモデル 26 と既知の形式のみ対応します。上下は 5 または 6 段階、左右は 5 または 7 段階。湿度は 40～50% のうち対応する値を 5% 刻みで表示します。「しずか」には対応する風量情報と HEMS の読み戻しが必要です。
- 電源・温度・通常の風量は ECHONET Lite のままです。既存のエアコンにローカル DSIOT 経由で「しずか」、暖房時の加湿、自動運転時の湿度、加湿単独運転のプリセット、換気、上下・左右の風向を追加します。認識できる設定だけを表示し、圧縮機の状態と周波数は読み取り専用です。
- 暖房時の加湿は切、40%、45%、50%、連続。プリセットの変更で運転を開始したり、モードを切り替えたりしません。新しい設定は書き込み後に連続 2 回確認します。確認できない場合は再操作の前にアプリをご確認ください。
- バックアップ後、既存の設定を残したまま更新し、Home Assistant を再起動してください。HEMS の「再設定 → ダイキン拡張制御」で対応する機器を選択します。初期設定は無効です。信頼できる LAN でのみ使用してください。対応する場合は「しずか」も含まれます。
- 新規選択時に暖房・自動両方の湿度設定を確認できた場合のみ、従来の加湿スイッチと 8 段階設定が非表示になり、操作できなくなります。関連する自動化を見直してください。選択を解除すると元に戻ります。エアコンの ID は変わりません。
- 停止中の実機 1 台で 9 項目を個別に変更し、読み戻しと復元を確認しました。全機種・全設定・複数項目の同時書き込みや運転中の加湿・送風効果は未検証です。

## ダイキンの室内機「しずか」（任意）

「再構成」で、ローカル DSIOT に対応する単体のエアコンだけを選択します。初期状態では無効です。信頼できる LAN でのみご利用ください。「しずか」を選ぶと、ローカル HTTP で現在の運転モードの風量だけを変更し、DSIOT と ECHONET Lite の両方で結果を確認します。電源や設定温度は変更しません。確認に失敗した場合は、再操作の前に公式アプリで設定をご確認ください。選択を外すと従来の制御に戻ります。

`level_1` は「しずか」、`level_3` ～ `level_7` は固定風量 1 ～ 5、`auto` は自動です。互換性のため `level_2` と `level_8` はそれぞれ固定風量 1 と 5 に対応します。有効にする前に自動化の設定をご確認ください。通常の風量は ECHONET Lite で設定し、結果を読み取ります。暖房の風量設定は実機 1 台で確認済みです。冷房・自動・送風はシミュレーションのみで、除湿・単独加湿の「しずか」設定には対応していません。

## ユースケース

- エアコンをリモートまたはオートメーションで制御し、状態を監視する
- 太陽光発電システムの発電量や蓄電池の充電量を監視する
- 電力の安い深夜に沸き上げるようにエコキュートをスケジュール制御する
- 時刻や在宅状態に応じて電気錠を施錠・開錠する
- 日射量やスケジュールに応じて電動ブラインドやシャッターを開閉する
- 環境条件やスケジュールに応じて照明を制御する

## 対応機器

デバイスクラスは、検出されると自動的に処理されます。

- **検証済み** — 実機で動作確認済みです。
- **その他** — 実機で未検証のため、機器によっては正しく動作しない場合があります。

### 検証済みデバイスクラス

| クラスコード | 機器 | HA プラットフォーム |
|------------|------|------------------|
| 0x0130 | 家庭用エアコン | Climate |
| 0x0135 | 空気清浄機 | Fan |
| 0x0263 | 電動雨戸・シャッター | Cover |
| 0x026B | 電気温水器 | Water Heater |
| 0x026F | 電気錠 | Lock |
| 0x0272 | 瞬間式給湯器 |
| 0x0273 | 浴室暖房乾燥機 |
| 0x0279 | 住宅用太陽光発電 |
| 0x027B | 床暖房 |
| 0x027D | 蓄電池 |
| 0x027E | 電気自動車充放電器 |
| 0x0280 | 電力量メータ |
| 0x0281 | 水流量メータ |
| 0x0282 | ガスメータ |
| 0x0287 | 分電盤メータリング |
| 0x0290 | 一般照明 | Light |
| 0x0291 | 単機能照明 | Light |
| 0x02A3 | 照明システム | Light |
| 0x02A5 | マルチ入力PCS |
| 0x02A6 | ハイブリッド給湯機 |
| 0x03B7 | 冷蔵庫 |
| 0x03B8 | オーブンレンジ |
| 0x03BB | 炊飯器 |
| 0x05FD | スイッチ（JEM-A/HA端子対応） |
| 0x05FF | コントローラ |

## 対応機能

### Climate — 家庭用エアコン（0x0130）

- **運転モード**: オフ、自動、冷房、暖房、除湿、送風
- **風速**: 自動、弱（レベル 1）〜強（レベル 8）、9 段階
- **風向**: オフ、上下、左右、上下左右
- **温度**: 0〜50°C、1°C 刻み

### Fan — 空気清浄機 / 換気扇（0x0133、0x0134、0x0135）

- **風速**: 8 段階をパーセンテージにマッピング
- **プリセットモード**: 自動、手動

### Water Heater — 電気温水器（0x026B）

運転状態（EPC 0x80）、運転モード（EPC 0xB0）、目標温度（EPC 0xB3）を 1 つのエンティティに集約します。

- **運転モード**: `auto`（自動沸き上げ）、`manual`（手動沸き上げ）、`manual_off`（手動停止 / 外出）、`off`
- **目標温度**: EPC 0xB3 によるセット（機器の MRA 定義から導出した範囲、1°C 刻み）
- **現在温度**: 実測湯温（EPC 0xC1）— 単独センサーエンティティとしても公開

### Lock — 電気錠（0x026F）

- **施錠状態**: メイン錠（EPC 0xE0）とサブ錠（EPC 0xE1、広告されている場合）の両方が施錠されている場合に「施錠」と判定
- **ジャム状態**: アラームステータス（EPC 0xE5）が異常を報告している場合に表示
- **施錠 / 解錠**: メイン錠（EPC 0xE0）への書き込みのみ

### Cover — 電動ブラインド（0x0260）/ 電動シャッター（0x0263）

- **コマンド**: 開く、閉じる、停止（常に利用可能）
- **開度制御**（EPC 0xE1）: 機器がセット操作に対応している場合に利用可能、0〜100%
- **チルト制御**（EPC 0xE2）: 機器がセット操作に対応している場合に利用可能、0〜100%（0〜180° にマッピング）
- **状態**（EPC 0xEA）: 開、閉、開中、閉中、停止。広告されていない場合は開度パーセンテージにフォールバック

### Light — 照明（0x0290、0x0291、0x02A3、0x02A4）

| 機能 | 0x0290 一般 | 0x0291 単機能 | 0x02A3 システム | 0x02A4 拡張 |
|------|:-:|:-:|:-:|:-:|
| オン / オフ | ✓ | ✓ | ✓ | ✓ |
| 明るさ（EPC 0xB0、0〜100%） | ✓ | ✓ | ✓ | ✓ |
| 色温度（EPC 0xB1） | ✓ | — | — | — |
| 照明モードエフェクト（EPC 0xB6） | ✓ | — | — | — |

**色温度プリセット**（0x0290 のみ）: 電球色（2700 K）、白色（4000 K）、昼白色（5000 K）、昼光色（6500 K）。任意のケルビン値は最も近いプリセットに丸められます。

**照明モードエフェクト**（0x0290 のみ）: `auto`、`normal`（主照明）、`night`（常夜灯）、`color`（カラー照明）。

### 汎用エンティティプラットフォーム

その他すべてのプロパティは、ECHONET Lite プロパティ定義に基づいて自動マッピングされます。

| 条件 | 書き込み可能 | 読み取り専用 |
|------|-----------|------------|
| 2 値 enum | Switch | Binary Sensor |
| 3 値以上 enum | Select | Sensor（enum） |
| 1 値 enum | Button | — |
| 数値 | Number | Sensor |

### 日時・時間量

platformは定義のreadable / writableで固定し、実機のset_epcsでは切り替えません。
書き込み可能な単体の暦日・日時・時刻はdate / datetime / timeとして公開します。
読み取り専用の定義では暦日と日時をDATE / TIMESTAMP sensorとし、時刻は対象外です。
実機がGETのみでも別platformやsensor用翻訳は追加せず、書込時にSET対応を確認します。
時間量はDURATIONのnumber / sensorとし、
2バイトなら分、3バイトなら秒を使います。表現できない精度は丸めず拒否します。

clockを除くreadonlyの「正常日時値 + 特殊状態」oneOfはsensor単独で公開し、
特殊状態はunknownとします。writable oneOfとobject / array内の日時は公開せず、
補助switchや復元用の記憶領域は追加しません。ノードプロファイルの日時は公開しません。

日時はHA全体のtimezoneで解釈し、zone / areaの配置は不要です。
timezone変更時はキャッシュを再解釈しますが、機器の時計を書き換えません。
DSTで存在しない・一意でない日時は読取時unknown、書込時エラーとします。
暦日・時刻・時間量はtimezone補正しません。

## メーカー独自拡張機能

ECHONET Lite 仕様の範囲を超えて、特定のメーカー向けにプロパティ定義が追加されています。機器のメーカーコードが一致した場合に自動的に適用されます。

### シャープ — 空気清浄機（0x0135）

シャープの空気清浄機は、メーカー独自の EPC 0xF1 を通じて追加の環境データを公開します。シャープの機器が検出されると、以下のセンサーエンティティが追加されます。

| エンティティ | 単位 | 説明 |
|------------|------|------|
| 明るさ | — | 明るい / 暗い |
| Temperature（温度） | °C | 本体内部で計測した室温 |
| Humidity（湿度） | %RH | 本体内部で計測した相対湿度 |
| PM2.5 | µg/m³ | 粒子状物質濃度 |

### シャープ — 住宅用太陽光発電（0x0279）

シャープの太陽光発電システムは、メーカー独自の EPC を通じてストリング単位の入力データを公開します。シャープの機器が検出されると、以下のセンサーエンティティが追加されます。

| エンティティ | 単位 | EPC |
|------------|------|-----|
| 入力電圧 1〜4 | V | 0xF2 |
| 入力電流 1〜4 | A | 0xF3 |
| 入力電力 1〜4 | W | 0xF4 |

### ニチコン — マルチ入力PCS（0x02A5）

ニチコンのトライブリッドは、メーカー独自の EPC を通じて系統との電力授受と宅内消費のデータを公開します。ニチコンの機器が検出されると、以下のセンサーエンティティが追加されます。

| エンティティ | 単位 | EPC |
|------------|------|-----|
| 系統瞬時電力 | W | 0xF5 |
| 宅内消費瞬時電力 | W | 0xF5（2 番目の値） |
| 積算買電電力量 | kWh | 0xF6 |
| 積算売電電力量 | kWh | 0xF6（2 番目の値） |

### シャープ — コントローラ（0x05FF）

シャープのホームエネルギーコントローラは、メーカー独自の EPC を通じて系統の売買電データを公開します。シャープの機器が検出されると、以下のセンサーエンティティが追加されます。

| エンティティ | 単位 | EPC |
|------------|------|-----|
| 瞬時売電電力 | W | 0xF2 |
| 瞬時買電電力 | W | 0xF3 |
| 積算売電電力量 | Wh | 0xF4 |
| 積算買電電力量 | Wh | 0xF5 |

## データ更新

インテグレーションはポーリングとイベント駆動更新の両方を使用します。

- **イベント駆動**: プロパティ変化通知（INF フレーム）に対応した機器は、受信直後に状態を即時反映します。
- **適応プロパティポーリング**: 60 秒の基準間隔から開始し、応答遅延と失敗回数に応じて機器ごとに間隔を調整します。
- **高頻度レーン**: 瞬時値 EPC は必要に応じて fast poll ループで別スケジュールされます。
- **適応バッチサイズ**: 機器が部分応答を返す場合、学習した上限に基づいて EPC 要求をチャンク化します。
- **実効ポーリング集合**: 無効化された entity はランタイムのポーリング対象から除外されます。
- **機器の再探索**: 1 時間ごとにマルチキャストで再探索するため、新たに参加した機器も自動検出されます。
- **ヘルスモニタリング**: 5 分間 ECHONET Lite フレームを受信しない場合、修復イシューを作成します。

## インストール

### HACS（推奨）

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lanpili&repository=hems_echonet_lite&category=integration)

1. 上のボタンを選択するか、HACS のカスタムリポジトリに `https://github.com/lanpili/hems_echonet_lite` を「インテグレーション」として追加します。
2. **HEMS Echonet Lite Enhanced** の正式版 `v0.10.0` を選んでインストールします。
3. Home Assistant を再起動します。

### 手動インストール

1. `custom_components/echonet_lite` を Home Assistant の `custom_components` ディレクトリにコピーします。
2. Home Assistant を再起動します。

## 前提条件

- Home Assistant 2026.11.0 以降
- Home Assistant と同一ローカルネットワーク上に ECHONET Lite 対応機器が存在すること
- ネットワーク上で UDP マルチキャストトラフィック（アドレス 224.0.23.0、ポート 3610）が許可されていること
- Home Assistant ホストがマルチホーム構成の場合は、224.0.23.0 へマルチキャストトラフィックを送るルートを設定すること（例: `ip route replace 224.0.23.0/32 dev eth0`）
- コンテナや VM で Home Assistant を実行している場合は、マルチキャストトラフィックが適切に転送されていること（例: Docker の `network_mode: host`）

## 設定

1. **設定 → デバイスとサービス → インテグレーションを追加** を開きます。
2. **「HEMS Echonet Lite Enhanced」** を検索します。
3. ネットワークインターフェースを選択します。
   - **自動**（`0.0.0.0`）: すべてのインターフェースでリッスン（推奨）
   - **特定の IP**: 特定のネットワークインターフェースにバインド
4. インテグレーションが ECHONET Lite マルチキャストグループ（224.0.23.0:3610）でのリッスンを開始し、機器を自動検出します。

> Home Assistant インストールごとに 1 つのインスタンスのみ許可されます。

### 再設定

ネットワークインターフェースはいつでも **設定 → デバイスとサービス → HEMS Echonet Lite Enhanced → 再設定** から変更できます。

## 使用例

### スケジュールによるエアコン制御

外出時にエアコンを自動でオフにし、帰宅前に再起動します。

```yaml
automation:
  - alias: "外出時にエアコンをオフ"
    triggers:
      - trigger: state
        entity_id: group.everyone
        to: not_home
    actions:
      - action: climate.turn_off
        target:
          entity_id: climate.living_room_air_conditioner

  - alias: "帰宅前に冷房を開始"
    triggers:
      - trigger: state
        entity_id: group.everyone
        to: home
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.living_room_air_conditioner
        data:
          hvac_mode: cool
          temperature: 26
```

### 深夜の割安電力でエコキュートを沸き上げ

電気料金が安い深夜帯に電気温水器を沸き上げるようスケジュール設定します。

```yaml
automation:
  - alias: "深夜に沸き上げ開始"
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: water_heater.set_operation_mode
        target:
          entity_id: water_heater.electric_water_heater
        data:
          operation_mode: auto

  - alias: "朝に沸き上げ停止"
    triggers:
      - trigger: time
        at: "06:00:00"
    actions:
      - action: water_heater.set_operation_mode
        target:
          entity_id: water_heater.electric_water_heater
        data:
          operation_mode: manual_off
```

### 就寝時の自動施錠

毎晩決まった時間に電気錠を施錠し、解錠状態だった場合は通知を送ります。

```yaml
automation:
  - alias: "就寝時に自動施錠"
    triggers:
      - trigger: time
        at: "23:30:00"
    conditions:
      - condition: state
        entity_id: lock.front_door
        state: unlocked
    actions:
      - action: lock.lock
        target:
          entity_id: lock.front_door
      - action: notify.mobile_app
        data:
          message: "玄関が施錠されていなかったため、自動的に施錠しました。"
```

### 日没時にブラインドを閉じる

日没に合わせて電動ブラインドを自動で閉じます。

```yaml
automation:
  - alias: "日没時にブラインドを閉じる"
    triggers:
      - trigger: sun
        event: sunset
        offset: "-00:30:00"
    actions:
      - action: cover.close_cover
        target:
          entity_id: cover.living_room_blind
```

## 既知の制限事項

- IPv4 ネットワークのみ対応しています。
- ネットワーク上で UDP マルチキャストが有効になっている必要があります。
- 機器がプロパティマップでアドバタイズしていないプロパティは利用できない場合があります。
- 実機で未検証のデバイスクラスは、正しく動作しない場合があります。
- インストールごとに 1 つのインテグレーションインスタンスのみサポートしています。

## トラブルシューティング

### 機器が検出されない

インテグレーション設定後、機器がまったく表示されない場合。

1. ECHONET Lite 対応機器の電源が入っており、ネットワークに接続されていることを確認します。
2. UDP マルチキャストトラフィック（224.0.23.0:3610）がネットワーク上で許可されていることを確認します。
3. Docker を使用している場合は、コンテナが `network_mode: host` を使用しているか、マルチキャストルーティングが正しく設定されていることを確認します。
4. インテグレーション設定で **自動** の代わりに特定のネットワークインターフェースを選択してみてください。
5. `echonet_lite` または `pyhems` に関するエラーメッセージがないか、Home Assistant ログを確認します。

### 一部の機器が検出されない

一部の ECHONET Lite 機器は表示されるが、他の機器が表示されない場合。

1. 一部の機器は応答に時間がかかることがあります。再探索は 1 時間ごとに実行されるため、数分待ってから再確認してください。
2. **設定 → デバイスとサービス → HEMS Echonet Lite Enhanced → ⋮ → 再読み込み** からインテグレーションを再読み込みしてみてください。
3. 機器が ECHONET Lite に対応しているか確認してください。一部の家電はデフォルトで ECHONET Lite が無効になっており、メーカーのアプリや設定から有効化が必要な場合があります。

### 機器が「使用不可」と表示される

機器は検出されたが、後に「使用不可」と表示される場合。

1. 機器のネットワーク接続と電源状態を確認します。
2. 機器がネットワーク通信を無効にする省電力モードに入っていないか確認します。
3. **設定 → システム → 修復** でインテグレーションが報告している問題がないか確認し、提示された解決手順に従ってください。

### 修復イシュー

インテグレーションは以下の状況で修復イシューを自動作成します。

- **ランタイム非活性**: 5 分間 ECHONET Lite フレームを受信していない — 機器の電源とネットワーク接続を確認してください。
- **ランタイムクライアントエラー**: ネットワークエラーが発生した — 修復フローを使用してサービスを再起動してください。

## インテグレーションの削除

インテグレーションを削除するには、**設定 → デバイスとサービス** を開き、**HEMS Echonet Lite Enhanced** を選択して **削除** を選びます。

### 個別機器の削除

個々の機器は **設定 → デバイスとサービス → HEMS Echonet Lite Enhanced → （機器） → 削除** から削除できますが、機器がローカルネットワーク上でアクティブでない場合のみ（インテグレーションから到達不能な場合のみ）削除できます。

機器がまだ検出されている場合（電源が入っており応答している場合）、削除は拒否されます。先に機器の電源をオフにするか、ネットワークから切り離してから再試行してください。

## 謝辞

- [ECHONET コンソーシアム](https://echonet.jp/) — ECHONET Lite 仕様の策定
- [pyhems](https://github.com/sayurin/pyhems) — ECHONET Lite プロトコル処理ライブラリ
