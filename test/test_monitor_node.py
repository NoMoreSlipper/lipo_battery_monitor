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
"""monitor_node の統合テスト（rclpyが必要。ない環境ではスキップ）."""

import time

import pytest

rclpy = pytest.importorskip('rclpy')
from sensor_msgs.msg import BatteryState  # noqa: E402
from std_msgs.msg import Bool, Float32, String  # noqa: E402

from lipo_battery_monitor.monitor_node import LipoBatteryMonitor  # noqa: E402


@pytest.fixture()
def ros():
    rclpy.init()
    yield
    rclpy.shutdown()


def _spin_until(node, predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
        if predicate():
            return True
    return False


def test_voltage_topic_publishes_state(ros):
    monitor = LipoBatteryMonitor()
    tester = rclpy.create_node('tester')
    received = {}
    tester.create_subscription(
        BatteryState, '/lipo_battery_monitor/battery_state',
        lambda m: received.__setitem__('state', m), 10)
    tester.create_subscription(
        String, '/lipo_battery_monitor/status',
        lambda m: received.__setitem__('status', m.data), 10)
    tester.create_subscription(
        Bool, '/lipo_battery_monitor/low_battery',
        lambda m: received.__setitem__('low', m.data), 10)
    pub = tester.create_publisher(
        Float32, '/lipo_battery_monitor/voltage', 10)

    # 購読が確立するまで少し回してから、満充電の3セル電圧を送る
    for _ in range(10):
        rclpy.spin_once(monitor, timeout_sec=0.05)
        rclpy.spin_once(tester, timeout_sec=0.05)
    msg = Float32()
    msg.data = 12.6
    pub.publish(msg)

    def done():
        pub.publish(msg)
        rclpy.spin_once(tester, timeout_sec=0.05)
        return ('state' in received and 'status' in received
                and 'low' in received)

    assert _spin_until(monitor, done)
    assert received['state'].voltage == pytest.approx(12.6)
    assert received['state'].percentage == pytest.approx(1.0)
    assert received['status'] == 'ok'
    assert received['low'] is False

    tester.destroy_node()
    monitor.destroy_node()


def test_low_voltage_warns(ros):
    monitor = LipoBatteryMonitor()
    tester = rclpy.create_node('tester2')
    received = {}
    tester.create_subscription(
        String, '/lipo_battery_monitor/status',
        lambda m: received.__setitem__('status', m.data), 10)
    tester.create_subscription(
        Bool, '/lipo_battery_monitor/low_battery',
        lambda m: received.__setitem__('low', m.data), 10)
    pub = tester.create_publisher(
        Float32, '/lipo_battery_monitor/voltage', 10)

    for _ in range(10):
        rclpy.spin_once(monitor, timeout_sec=0.05)
        rclpy.spin_once(tester, timeout_sec=0.05)
    msg = Float32()
    msg.data = 10.5  # 3セルで3.5V/セル = 残量10%
    pub.publish(msg)

    def done():
        pub.publish(msg)
        rclpy.spin_once(tester, timeout_sec=0.05)
        return 'status' in received and 'low' in received

    assert _spin_until(monitor, done)
    assert received['status'] == 'critical'
    assert received['low'] is True

    tester.destroy_node()
    monitor.destroy_node()
