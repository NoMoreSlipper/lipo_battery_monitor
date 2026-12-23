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
"""battery.py の単体テスト（ROSなしで実行可能）."""

import pytest

from lipo_battery_monitor.battery import (
    charge_percent,
    detect_cells,
    evaluate,
    parse_voltage_text,
    status_of,
)


@pytest.mark.parametrize('voltage,cells', [
    (4.2, 1), (3.7, 1), (8.4, 2), (7.4, 2),
    (12.6, 3), (11.1, 3), (16.8, 4), (14.8, 4),
    (25.2, 6), (22.2, 6),
])
def test_detect_cells(voltage, cells):
    assert detect_cells(voltage) == cells


def test_detect_cells_rejects_non_positive():
    with pytest.raises(ValueError):
        detect_cells(0)
    with pytest.raises(ValueError):
        detect_cells(-12.0)


@pytest.mark.parametrize('per_cell,percent', [
    (4.20, 100.0), (4.10, 95.0), (3.80, 60.0),
    (3.70, 40.0), (3.50, 10.0), (3.00, 0.0),
])
def test_charge_percent_table_points(per_cell, percent):
    assert charge_percent(per_cell) == pytest.approx(percent)


def test_charge_percent_interpolates():
    # 3.70V(40%)と3.75V(50%)の中間は45%
    assert charge_percent(3.725) == pytest.approx(45.0)


def test_charge_percent_clamps():
    assert charge_percent(4.30) == 100.0
    assert charge_percent(2.50) == 0.0


def test_charge_percent_monotonic():
    voltages = [3.0 + 0.05 * i for i in range(25)]
    percents = [charge_percent(v) for v in voltages]
    assert percents == sorted(percents)


@pytest.mark.parametrize('percent,status', [
    (100.0, 'ok'), (31.0, 'ok'), (30.0, 'warn'),
    (16.0, 'warn'), (15.0, 'critical'), (0.0, 'critical'),
])
def test_status_of(percent, status):
    assert status_of(percent) == status


def test_status_of_custom_thresholds():
    assert status_of(50.0, warn_percent=60.0,
                     critical_percent=20.0) == 'warn'


def test_evaluate_auto_cells():
    result = evaluate(12.6)
    assert result['cells'] == 3
    assert result['cell_voltage'] == pytest.approx(4.2)
    assert result['percent'] == pytest.approx(100.0)
    assert result['status'] == 'ok'


def test_evaluate_low_battery():
    # 3セルで10.5V = 3.5V/セル = 残量10% -> critical
    result = evaluate(10.5)
    assert result['cells'] == 3
    assert result['percent'] == pytest.approx(10.0)
    assert result['status'] == 'critical'


def test_evaluate_explicit_cells():
    # 放電しきった4セル(12.0V)は自動判定では3セルに見えるため明示する
    result = evaluate(12.0, cells=4)
    assert result['cells'] == 4
    assert result['cell_voltage'] == pytest.approx(3.0)
    assert result['percent'] == pytest.approx(0.0)


def test_evaluate_rejects_non_positive():
    with pytest.raises(ValueError):
        evaluate(0)


@pytest.mark.parametrize('text,expected', [
    ('12.34', 12.34),
    ('12.34V', 12.34),
    ('12.34 V', 12.34),
    ('voltage: 12.34', 12.34),
    ('12.34 # comment', 12.34),
    ('# comment\n\n11.10\n', 11.10),
])
def test_parse_voltage_text(text, expected):
    assert parse_voltage_text(text) == pytest.approx(expected)


def test_parse_voltage_text_no_value():
    with pytest.raises(ValueError):
        parse_voltage_text('# only comments\n')
    with pytest.raises(ValueError):
        parse_voltage_text('')


@pytest.mark.parametrize('voltage', [float('inf'), float('-inf'),
                                     float('nan')])
def test_evaluate_rejects_non_finite(voltage):
    with pytest.raises(ValueError):
        evaluate(voltage)
