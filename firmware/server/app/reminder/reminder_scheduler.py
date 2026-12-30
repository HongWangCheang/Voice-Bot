"""控制台空闲时后台计时，语音模式在录音和播放之间领取提醒。"""

from contextlib import contextmanager
from sqlite3 import Error as SQLiteError
from threading import Event, Thread
from time import sleep, time


class ReminderScheduler:
    def __init__(self, store, announce):
        self.store = store
        self.announce = announce
        self._db_warning = False

    @contextmanager
    def waiting_for_input(self, voice_enabled):
        # input 会阻塞主线程。读到命令后先等当前播报结束，再交还麦克风和扬声器。
        stop = Event()

        def run():
            while not stop.is_set():
                self.deliver_due(voice_enabled=voice_enabled, stop=stop)
                stop.wait(1)

        worker = Thread(target=run, name="mochi-reminders", daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join()

    def deliver_due(self, *, voice_enabled=True, before_play=None, stop=None):
        played = False
        try:
            # 只在确实有到期提醒时暂停唤醒。限制连续播报数量，给用户留出说话的机会。
            for _ in range(3):
                if stop is not None and stop.is_set():
                    break
                item = self.store.claim_due(int(time()))
                if item is None:
                    break

                success = False
                try:
                    if voice_enabled and not played and before_play is not None:
                        before_play()
                    text = f"时间到啦，提醒你，{item.content}。"
                    print(f"\n[提醒 {item.id}] {text}", flush=True)
                    if voice_enabled:
                        self.announce(text)
                    success = True
                except Exception as error:
                    print(f"[提醒 {item.id}] 播报失败（{type(error).__name__}）。")
                finally:
                    self.store.finish(item, int(time()), success)

                if not success:
                    break
                played = True
                if voice_enabled:
                    sleep(0.3)
            self._db_warning = False
        except (SQLiteError, OSError, ValueError) as error:
            if not self._db_warning:
                print(f"[提醒] 无法处理到期提醒（{type(error).__name__}），稍后再试。")
                self._db_warning = True
