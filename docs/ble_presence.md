# 教員室の在室表示と「応答不可」の設定

先生が携帯するM5StickCの電波を、教員室前のRaspberry Pi Pico 2 Wで受信します。上段は「教員the room」と教員室の在室状況、黒い横線（2ピクセル）の下は現在地と一言コメントです。

| 表示 | 条件 |
| --- | --- |
| 在室中 | 対象のM5StickCから−92 dBmを上回る電波を受信 |
| 応答不可 | 在室中に先生がPicoのメニューで手動設定 |
| 不在 | −92 dBm以下の受信が15秒続いた、または強い信号が30秒間届かなかった |
| 判定中 | 起動後、最初の判定が確定するまで |

**在室判定の対象は教員室だけです。** 別の教室に移動した場合も、教員室から離れたと判定すれば「不在」と表示します。移動先は自動判定しません。Webで「3階 302教室」などを登録すると、在室状況とは独立して現在地に表示されます。電波の変化や「応答不可」の操作で、現在地と一言コメントは変わりません。

## 「応答不可」の操作

1. ホームに「在室中」と表示されているときに、Picoの方向キーでメニューを開きます。
2. 下を1回押して「応答不可（在室中のみ）」を選び、CENTERを押します。ホームに戻り、「応答不可」と表示されます。
3. 対応を再開するときは、同じ操作で「在室中」に戻します。

「不在」または「判定中」のときには設定できません。退室が確定すると自動で解除され、再入室時には「在室中」に戻ります。設定はPicoのメモリだけに保持し、再起動でも解除されます。既存の「在室クイック切替」は現在地を変更する別の機能です。

## 使用機器・ソフトウェア

- M5StickC（ESP32搭載、初代を想定）、USBデータケーブル、Arduino IDE 2.x
- Arduino IDEのM5Stackボードパッケージ（ESP32 BLEライブラリを含む）、M5Unified、M5GFX
- Raspberry Pi Pico 2 W、USBデータケーブル、Pico 2 W対応MicroPython、Thonny
- BLEのペアリングや追加通信モジュールは不要

## 送信器の導入

1. [Arduino IDE](https://www.arduino.cc/en/software) をインストールします。
2. Arduino IDEの「ファイル → 基本設定 → 追加のボードマネージャのURL」に次を追加します。

   ```text
   https://static-cdn.m5stack.com/resource/arduino/package_m5stack_index.json
   ```

3. ボードマネージャでM5Stackをインストールし、実際のM5StickCのボードを選択します。
4. ライブラリマネージャでM5UnifiedとM5GFX（依存ライブラリを含む）をインストールします。
5. [ble_beacon.ino](../m5stickc/ble_beacon/ble_beacon.ino) をArduino IDEで開き、USBポートを選択して書き込みます。
6. 画面に `M5_BEACON_01` と `TRANSMITTING` が表示されることを確認します。

既定のAdvertising方式は接続不要の非接続型で、設定間隔は200 ms（320 × 0.625 ms）です。BLE規格上のランダム遅延やパケット欠落により、個々の受信間隔は一定ではありません。初代StickCを想定しており、コンパイル・実機動作は利用するボードパッケージで確認してください。

## 電子ペーパーへの導入

PR #3 の横向き日本語UI（`aad862a`）を導入済みなら、次の4ファイルで更新できます。端末上の変更を残したい場合は先にバックアップしてください。USBでPicoを接続し、Thonnyなどのシリアル接続を閉じて、mpremoteを導入した環境でリポジトリ直下から実行します。

```sh
python -m mpremote connect auto fs cp pico/ble_receiver.py :ble_receiver.py + fs cp pico/lib/epaper_ui.py :epaper_ui.py + fs cp pico/lib/epaper_lab.py :epaper_lab.py + fs cp pico/main.py :main.py + reset
```

この操作は端末上の同名ファイルを更新します。`config.py`、`device_token.txt`、`ca.pem`、設定ファイルには触れません。Thonnyでも同じ4ファイルをPicoのルートにコピーし、再起動できます。

初回導入や旧版の縦向きUIからの更新は、[README](../README.md) の全体セットアップに従ってください。転送スクリプトにはWorkerのTLS検証用の `pico/ca.pem` が必要です。ペアリング済み端末で設定を維持し全コードを転送する場合は `python3 scripts/copy_to_pico.py --code-only` を使います。

既存のWeb画像にもPicoが黒線と在室状況を重ねるため、端末表示の更新にWorkerの再デプロイは不要です。Webプレビューにも黒線を表示する場合は、更新版のWorkerを反映してください。在室状況は端末だけに表示します。

### 実機での確認手順

1. M5StickCを近づけ、「在室中」と黒線を確認します。表示欄がなければUSBシリアルで `BLE scan unavailable` とファームウェアのBluetooth対応を確認してください。
2. Webから現在地と赤字の伝言を送り、「応答不可」に切り替えます。本文が残り、同じ操作で「在室中」に戻ることを確認します。
3. 再び「応答不可」にして、弱い信号を15秒以上受信できる距離まで離れます。「不在」になってから近づけ、「在室中」に戻ることを確認します。
4. 「応答不可」にしてM5StickCの電源を切り、最後の強い受信から約30秒で「不在」への更新が始まることを確認します。不在中にWebで別の教室名と伝言を登録し、近距離で送信を再開します。教室名と伝言を維持して「在室中」に戻ります。
5. メニュー操作中は表示を切り替えず、ホームに戻ると最新の判定が反映されることを確認します。QRコード、スリープ中もBLEによる画面の書き換えはありません。

赤色を含む画面や高画質モードでは、判定後の全画面更新にも時間がかかります。電子ペーパー版はWi-Fiとの併用のため100 msごとに30 msスキャンします。描画はメインループで行い、状態が変わらない受信では画面を更新しません。従来のWeb更新、手動更新、残像除去は引き続き動作します。

## 受信強度を単独で測定する場合（Thonny）

1. [Pico 2 W用MicroPythonファームウェア](https://micropython.org/download/RPI_PICO2_W/) を導入し、ThonnyでPico 2 Wを選択します。
2. Shellで `import bluetooth` が成功することを確認します。
3. [ble_receiver.py](../pico/ble_receiver.py) をThonnyで開き、Picoへ保存する場合は `ble_receiver.py` の名前で保存します（既存の `main.py` を上書きしない）。
4. 実行前に既存のプログラムが動いている場合は停止し、F5でBLE測定用スクリプトを実行します。
5. メニューの「表示（View）→ プロッター（Plotter）」を有効にします。
6. M5StickCを近づけたり遠ざけたりし、Shellとグラフを確認します。停止はThonnyの停止ボタンまたはCtrl+Cです。

グラフには実測RSSI、直近10点の移動平均、上下限（0、-100 dBm）、退出判定基準（-92 dBm）を出力します。定数の表示はPlotterの自動スケールを利用した擬似的な固定範囲で、範囲外の値が出れば拡張されることがあります。

## 判定条件

| パラメータ | 既定値 | 意味 |
| --- | ---: | --- |
| TARGET_NAME | M5_BEACON_01 | 発信器の識別名 |
| N | 10 | 移動平均の点数 |
| THRESHOLD | -92 dBm | 教室での測定に基づく暫定値。この値以下を弱い信号と判定 |
| EXIT_TIME | 15000 ms | 弱いRSSIが継続した場合の退出確定時間 |
| ABSENCE_TIME | 30000 ms | 受信開始または最後の強い信号から不在を推定するまでの時間 |
| MAX_RX_GAP | 3000 ms | 受信が途切れた場合に弱信号タイマーをリセットする暫定値 |

- RSSIが−92 dBmを上回ると在室と判断し、退室判定タイマーをリセットします。在室が続く間は「応答不可」を維持します。
- RSSIが−92 dBm以下の受信が3秒以下の間隔で15秒以上続けば「不在」にします。判定が確定するまでは直前の状態を維持します。
- 受信途絶や断続的な弱い信号でも、受信開始または最後の強い信号から30秒で「不在」にします。「不在」は強い信号が届くまで維持します。
- 移動平均はグラフ用で、在室判定にはRSSI実測値を使用します。画面の更新中は描画完了後に新しい判定を反映します。

### 設置場所での調整

−92 dBmは教員室専用に測定した値ではありません。先生の机、教員室の出入口、廊下、隣室で、実際にM5StickCを携帯した状態のRSSIを比較してください。壁、人体や端末の向きでも強度が変わります。隣室から強い電波が届けば「在室中」、電池切れや遮蔽物で届かなければ「不在」と誤判定することがあります。受信機1台で部屋の境界を正確に識別することはできません。

## テスト

判定ロジックとAdvertisingデータ解析はPC上のPythonでもテストできます。

```sh
python -m unittest discover -s tests -v
```

実運用では本人の同意を得て、必要な所在情報だけを扱ってください。

## 参考資料

- [M5StickC Arduino開発ガイド](https://docs.m5stack.com/ja/arduino/m5stickc/program)
- [M5Stackボードマネージャ](https://docs.m5stack.com/en/arduino/arduino_board)
- [MicroPython Bluetooth API](https://docs.micropython.org/en/latest/library/bluetooth.html)
- [MicroPython time API](https://docs.micropython.org/en/latest/library/time.html)
- [Thonny Shell / Plotter](https://github.com/thonny/thonny/blob/master/thonny/plugins/help/shell.rst)
