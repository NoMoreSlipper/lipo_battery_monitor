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
"""
LiPoバッテリーの残量推定ロジック（ROSに依存しない純粋関数群）.

無負荷（静置）時のセルあたり電圧と残量の対応表から、線形補間で
残量パーセントを推定します。負荷がかかっている間は電圧が下がるため、
推定値は実際より低めに出ることがあります。
"""

import math

# セルあたり電圧[V] -> 残量[%]（無負荷時の目安）
_CELL_TABLE = (
    (3.00, 0.0),
    (3.30, 5.0),
    (3.50, 10.0),
    (3.60, 20.0),
    (3.70, 40.0),
    (3.75, 50.0),
    (3.80, 60.0),
    (3.85, 70.0),
    (3.90, 80.0),
    (4.00, 90.0),
    (4.10, 95.0),
    (4.20, 100.0),
)

MAX_CELL_VOLTAGE = 4.20
MIN_CELL_VOLTAGE = 3.00


def detect_cells(voltage: float) -> int:
    """
    パック電圧からセル数を推定する.

    満充電電圧 4.2V/セル を超えない最小のセル数を返します。
    例: 12.6V -> 3セル, 16.8V -> 4セル, 7.4V -> 2セル。
    """
    if not math.isfinite(voltage) or voltage <= 0:
        raise ValueError('voltage must be positive')
    return max(1, math.ceil(voltage / MAX_CELL_VOLTAGE - 1e-6))


def cell_voltage(voltage: float, cells: int) -> float:
    """パック電圧からセルあたり電圧を求める."""
    if cells < 1:
        raise ValueError('cells must be at least 1')
    return voltage / cells


def charge_percent(per_cell_voltage: float) -> float:
    """セルあたり電圧から残量パーセント（0〜100）を推定する."""
    if per_cell_voltage <= _CELL_TABLE[0][0]:
        return 0.0
    if per_cell_voltage >= _CELL_TABLE[-1][0]:
        return 100.0
    for (v0, p0), (v1, p1) in zip(_CELL_TABLE, _CELL_TABLE[1:]):
        if v0 <= per_cell_voltage <= v1:
            ratio = (per_cell_voltage - v0) / (v1 - v0)
            return p0 + ratio * (p1 - p0)
    raise AssertionError('unreachable')


def status_of(percent: float, warn_percent: float = 30.0,
              critical_percent: float = 15.0) -> str:
    """残量パーセントから状態文字列を返す（ok / warn / critical）."""
    if percent <= critical_percent:
        return 'critical'
    if percent <= warn_percent:
        return 'warn'
    return 'ok'


def evaluate(voltage: float, cells: int = 0,
             warn_percent: float = 30.0,
             critical_percent: float = 15.0) -> dict:
    """
    パック電圧を評価し、セル数・セル電圧・残量・状態をまとめて返す.

    cells=0 のときは電圧からセル数を自動判定します。
    """
    if not math.isfinite(voltage) or voltage <= 0:
        raise ValueError('voltage must be positive')
    if cells == 0:
        cells = detect_cells(voltage)
    per_cell = cell_voltage(voltage, cells)
    percent = charge_percent(per_cell)
    return {
        'cells': cells,
        'cell_voltage': per_cell,
        'percent': percent,
        'status': status_of(percent, warn_percent, critical_percent),
    }


def parse_voltage_text(text: str) -> float:
    """
    電圧ファイルの内容から電圧値を取り出す.

    対応形式の例: "12.34", "12.34V", "voltage: 12.34", "12.34 # comment"
    空行とコメント行（#で始まる行）は読み飛ばし、最初に見つかった
    数値を返します。数値がなければ ValueError を送出します。
    """
    for raw_line in text.splitlines():
        line = raw_line.split('#', 1)[0].strip()
        if not line:
            continue
        # "voltage: 12.34" のようなラベル付き形式に対応
        if ':' in line:
            line = line.rsplit(':', 1)[1].strip()
        token = line.split()[0].rstrip('Vv')
        try:
            return float(token)
        except ValueError:
            continue
    raise ValueError('no voltage value found')
