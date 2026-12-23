# lipo_battery_monitor

LiPo（リチウムポリマー）バッテリーのパック電圧から、セル数と残量を推定して配信する ROS 2 パッケージです。

ロボットやドローンでは、LiPoバッテリーを過放電させるとバッテリーが劣化したり、最悪の場合は発火の危険があります。一方で、多くの電圧計やマイコンは「電圧」しか出力してくれません。このパッケージは電圧を受け取り、

- セル数の自動判定（例: 12.6V → 3セル）
- 無負荷時電圧と残量の対応表からの残量推定（線形補間）
- 残量に応じた状態判定（`ok` / `warn` / `critical`）と警告配信

を行い、他のノードが「残量が減ったら帰還する」「警告を出す」といった判断に使える形で配信します。

## 動作環境

- ROS 2 Jazzy Jalisco / Humble Hawksbill（Python 3.10 以上）
- ROS 2 以外に追加で必要なソフトウェアはありません（標準ライブラリのみ使用）

## ノード

### lipo_battery_monitor

電圧を受け取り、残量と状態を配信するノードです。

#### 購読するトピック

| トピック名 | 型 | 説明 |
|---|---|---|
| `~/voltage` | `std_msgs/msg/Float32` | バッテリーのパック電圧 [V] |

#### 配信するトピック

| トピック名 | 型 | 説明 |
|---|---|---|
| `~/battery_state` | `sensor_msgs/msg/BatteryState` | 電圧と残量（`percentage` は 0.0〜1.0） |
| `~/status` | `std_msgs/msg/String` | 状態。`ok` / `warn` / `critical` のいずれか |
| `~/low_battery` | `std_msgs/msg/Bool` | 残量が警告閾値以下になると `True` |

#### パラメータ

| 名前 | 型 | 初期値 | 説明 |
|---|---|---|---|
| `cells` | int | `0` | セル数。`0` のときは電圧から自動判定 |
| `warn_percent` | double | `30.0` | この残量[%]以下で `warn` |
| `critical_percent` | double | `15.0` | この残量[%]以下で `critical` |
| `voltage_file` | string | `''` | 電圧を書いたファイルのパス。指定すると定期的に読み取る |
| `file_poll_period_sec` | double | `1.0` | ファイル読み取り間隔 [秒] |

#### ファイル入力について（外部機器との連携）

電圧トピックを配信するノードがない環境でも使えるよう、ファイルからの入力に対応しています。`voltage_file` に、電圧計やロガー、他プログラムが出力するテキストファイル（デバイスファイルを含む）のパスを指定すると、定期的に読み取って同じように残量を配信します。

対応する形式の例:

```text
12.34
12.34V
voltage: 12.34
12.34 # comment
```

## 使い方

ワークスペースにこのパッケージを置いてビルドします（ROS 2 の標準的な手順です）。

```bash
$ colcon build --packages-select lipo_battery_monitor
$ source install/setup.bash
```

ノードを起動します。

```bash
$ ros2 run lipo_battery_monitor monitor_node
```

別のターミナルから電圧を流して動作を確認できます。以下は満充電の3セル（12.6V）の例です。

```bash
$ ros2 topic pub --once /lipo_battery_monitor/voltage std_msgs/msg/Float32 "{data: 12.6}"
$ ros2 topic echo /lipo_battery_monitor/battery_state
$ ros2 topic echo /lipo_battery_monitor/status
```

残量が少ない例（3セルで10.5V = 残量約10%）では、`status` が `critical` になり、`low_battery` が `True` になります。

```bash
$ ros2 topic pub --once /lipo_battery_monitor/voltage std_msgs/msg/Float32 "{data: 10.5}"
```

launch ファイルも使えます。セル数を明示したり、電圧ファイルを指定したりできます。

```bash
$ ros2 launch lipo_battery_monitor lipo_battery_monitor.launch.py cells:=4
$ ros2 launch lipo_battery_monitor lipo_battery_monitor.launch.py voltage_file:=/tmp/voltage.txt
```

## 残量推定の仕組みと注意点

- セル数は「満充電電圧 4.2V/セルを超えない最小のセル数」として判定します（例: 12.6V → 3セル、16.8V → 4セル）。
- 残量は、無負荷時のセルあたり電圧と残量の対応表（3.0V=0%、3.7V=40%、3.8V=60%、4.2V=100% など）から線形補間で推定します。
- 負荷がかかっている間は電圧が下がるため、推定残量は実際より低めに出ます。正確な残量が必要な場合は、電流積算（クーロンカウンタ）方式と併用してください。
- 放電しきったバッテリーはセル数を誤判定することがあります（例: 12.0V は「満充電に近い3セル」にも「放電しきった4セル」にも見えます）。セル数が分かっている場合は `cells` パラメータで明示してください。

## テスト

残量計算ロジックの単体テストと、ノードに電圧トピックを流して配信を確認する統合テストがあります。

```bash
$ colcon test --packages-select lipo_battery_monitor
$ colcon test-result --verbose
```

計算ロジック（`lipo_battery_monitor/battery.py`）は ROS に依存しないため、`pytest` だけでも実行できます。

```bash
$ python3 -m pytest test/test_battery.py
```

GitHub Actions でも、ROS 2 Jazzy / Humble の両方でビルドとテストを実行しています。

## ライセンス

BSD-3-Clause License です。詳細は [LICENSE](LICENSE) を参照してください。

Copyright (c) 2026, Takumi Yamawaki
