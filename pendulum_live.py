"""Plot a pendulum's digital sensor events from the Pico GP26 RAM test."""

import argparse
from collections import deque
import csv
from datetime import datetime
import errno
import glob
import os
from pathlib import Path
import re
import select
from statistics import median

EVENT = re.compile(rb"(\d+),([01])")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Pico USB serial port")
    parser.add_argument("--active", type=int, choices=(0, 1), default=0,
                        help="Signal level while the pendulum is in front of the sensor")
    args = parser.parse_args()
    ports = [args.port] if args.port else sorted(glob.glob("/dev/cu.usbmodem*"))
    if len(ports) != 1:
        parser.error("Connect one Pico or specify its port with --port.")

    import matplotlib.pyplot as plt
    folder = Path(__file__).resolve().parent
    stem = "pendulum_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    csv_path = folder / (stem + ".csv")
    png_path = folder / (stem + ".png")

    figure, (period, duration) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    figure.suptitle("Колебания маятника")
    period.set_ylabel("Период T, с")
    duration.set(xlabel="Время от первого события, с", ylabel="Длительность прохода, с")
    for axis in (period, duration):
        axis.grid(alpha=0.25)

    period_line, = period.plot([], [], "o-", color="#2697CC", markersize=3)
    duration_line, = duration.plot([], [], "o-", color="#D64D91", markersize=3)
    status = figure.text(0.10, 0.015, "Ожидаю переходов GP26…", fontsize=9)
    figure.tight_layout(rect=(0, 0.045, 1, 0.95))

    levels, pass_times, widths = [], [], []
    period_times, periods = [], []
    recent_passes = deque(maxlen=3)
    recent_gaps = deque(maxlen=12)
    pending = b""
    first_ms = None
    start_ms = None
    last_ms = None

    fd = os.open(ports[0], os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    try:
        with csv_path.open("x", encoding="utf-8", newline="") as log:
            writer = csv.writer(log)
            writer.writerow(("time_s", "gpio_level", "pass_duration_s", "period_s"))
            log.flush()

            def update():
                nonlocal pending, first_ms, last_ms, start_ms
                if not select.select([fd], [], [], 0)[0]:
                    return
                try:
                    chunk = os.read(fd, 8192)
                except BlockingIOError:
                    return
                except OSError as error:
                    if error.errno not in (errno.EIO, errno.ENXIO, errno.ENODEV):
                        raise
                    chunk = b""

                if not chunk:
                    status.set_text("Pico отключена. Запись остановлена.")
                    timer.stop()
                    figure.canvas.draw_idle()
                    return

                lines = (pending + chunk).split(b"\n")
                pending = lines.pop()
                updated = False
                for line in lines:
                    match = EVENT.fullmatch(line.strip())
                    if not match:
                        continue
                    timestamp, level = map(int, match.groups())
                    if levels and (level == levels[-1] or timestamp <= last_ms):
                        continue
                    if first_ms is None:
                        first_ms = timestamp
                    last_ms = timestamp
                    seconds = (timestamp - first_ms) / 1000
                    width = None
                    estimate = None
                    # The first line may report a level inside an incomplete passage.
                    if levels and level == args.active:
                        start_ms = timestamp
                    elif start_ms is not None:
                        width = (timestamp - start_ms) / 1000
                        center = ((start_ms + timestamp) / 2 - first_ms) / 1000
                        if recent_passes:
                            gap = center - recent_passes[-1]
                            if recent_gaps and gap > 1.5 * median(recent_gaps):
                                recent_passes.clear()
                                recent_gaps.clear()
                                period_times.append(center)
                                periods.append(float("nan"))
                                pass_times.append(center)
                                widths.append(float("nan"))
                            else:
                                recent_gaps.append(gap)
                        recent_passes.append(center)
                        if len(recent_passes) == 3:
                            estimate = center - recent_passes[0]
                            period_times.append(center)
                            periods.append(estimate)
                        pass_times.append(center)
                        widths.append(width)
                        start_ms = None
                    levels.append(level)
                    writer.writerow((f"{seconds:.3f}", level,
                                     f"{width:.3f}" if width is not None else "",
                                     f"{estimate:.4f}" if estimate is not None else ""))
                    updated = True

                if updated:
                    log.flush()
                    period_line.set_data(period_times, periods)
                    duration_line.set_data(pass_times, widths)
                    for axis in (period, duration):
                        axis.relim()
                        axis.autoscale_view(scalex=False)
                    period.set_xlim(0, max(1, seconds * 1.03))
                    status.set_text(f"Записано переходов: {max(0, len(levels) - 1)}")
                    figure.canvas.draw_idle()

            timer = figure.canvas.new_timer(interval=50)
            timer.add_callback(update)
            timer.start()
            print(f"CSV: {csv_path}", flush=True)
            try:
                plt.show()
            finally:
                timer.stop()
                if levels:
                    figure.savefig(png_path, dpi=180)
                    print(f"Графики: {png_path}", flush=True)
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
