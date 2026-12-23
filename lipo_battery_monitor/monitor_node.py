# Copyright 2026 Takumi Yamawaki
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#    * Redistributions of source code must retain the above copyright
#      notice, this list of conditions and the following disclaimer.
#
#    * Redistributions in binary form must reproduce the above copyright
#      notice, this list of conditions and the following disclaimer in the
#      documentation and/or other materials provided with the distribution.
#
#    * Neither the name of the copyright holder nor the names of its
#      contributors may be used to endorse or promote products derived from
#      this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
"""LiPoバッテリー残量モニタノード.

入力（どちらか、または両方）:
  - トピック `~/voltage` (std_msgs/Float32): パック電圧[V]
  - ファイル（パラメータ `voltage_file`）: 電圧を書いたテキストファイルや
    デバイスファイルを定期的に読み取る。電圧計やロガーの出力との連携用。

出力:
  - トピック `~/battery_state` (sensor_msgs/BatteryState): 電圧と残量(0.0〜1.0)
  - トピック `~/status` (std_msgs/String): "ok" / "warn" / "critical"
  - トピック `~/low_battery` (std_msgs/Bool): 残量が警告閾値以下で True
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool, Float32, String

from lipo_battery_monitor.battery import evaluate, parse_voltage_text


class LipoBatteryMonitor(Node):
    """電圧を受け取り、LiPoの残量と状態を配信するノード."""

    def __init__(self):
        super().__init__('lipo_battery_monitor')

        self.declare_parameter('cells', 0)  # 0 = 電圧から自動判定
        self.declare_parameter('warn_percent', 30.0)
        self.declare_parameter('critical_percent', 15.0)
        self.declare_parameter('voltage_file', '')
        self.declare_parameter('file_poll_period_sec', 1.0)

        self._cells = int(self.get_parameter('cells').value)
        self._warn = float(self.get_parameter('warn_percent').value)
        self._critical = float(self.get_parameter('critical_percent').value)
        self._voltage_file = str(self.get_parameter('voltage_file').value)
        poll = float(self.get_parameter('file_poll_period_sec').value)

        self._state_pub = self.create_publisher(
            BatteryState, '~/battery_state', 10)
        self._status_pub = self.create_publisher(String, '~/status', 10)
        self._low_pub = self.create_publisher(Bool, '~/low_battery', 10)
        self._voltage_sub = self.create_subscription(
            Float32, '~/voltage', self._on_voltage, 10)

        self._last_status = None
        if self._voltage_file:
            self.create_timer(poll, self._on_file_timer)
            self.get_logger().info(
                f'電圧ファイルを読み取ります: {self._voltage_file}')

    def _on_voltage(self, msg: Float32) -> None:
        self._publish(float(msg.data))

    def _on_file_timer(self) -> None:
        try:
            with open(self._voltage_file, encoding='utf-8',
                      errors='replace') as f:
                voltage = parse_voltage_text(f.read())
        except (OSError, ValueError) as e:
            self.get_logger().warning(f'電圧ファイルを読めません: {e}')
            return
        self._publish(voltage)

    def _publish(self, voltage: float) -> None:
        try:
            result = evaluate(voltage, self._cells,
                              self._warn, self._critical)
        except ValueError as e:
            self.get_logger().warning(f'不正な電圧です: {voltage} ({e})')
            return

        state = BatteryState()
        state.header.stamp = self.get_clock().now().to_msg()
        state.voltage = voltage
        state.percentage = result['percent'] / 100.0
        state.present = True
        self._state_pub.publish(state)

        status = String()
        status.data = result['status']
        self._status_pub.publish(status)

        low = Bool()
        low.data = result['status'] != 'ok'
        self._low_pub.publish(low)

        if result['status'] != self._last_status:
            self.get_logger().info(
                f"{voltage:.2f}V ({result['cells']}セル, "
                f"{result['cell_voltage']:.2f}V/セル) "
                f"残量 {result['percent']:.0f}% 状態 {result['status']}")
            self._last_status = result['status']


def main(args=None):
    """ノードを起動してスピンする."""
    rclpy.init(args=args)
    node = LipoBatteryMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
