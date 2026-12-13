# ============================================
#  소리 하나 재생 (sound_ctl이 pythonw로 띄움)  2026-12-14
#  엄마 목소리와 같은 winsound 방식. winsound는 한 프로세스에 한 소리만 나므로 소리마다 이 프로그램을 따로 띄운다.
#    pythonw -I sound_player.py <wav> loop <TD pid>   배경음: 반복, TD가 꺼지거나 이 프로세스가 종료되면 멈춤
#    pythonw -I sound_player.py <wav> once <TD pid>   효과음: 한 번 재생 후 끝
# ============================================
import ctypes
import sys
import time
import winsound


def parent_alive(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not h:
        return False
    r = k.WaitForSingleObject(h, 0)
    k.CloseHandle(h)
    return r == 0x00000102                            # WAIT_TIMEOUT = 아직 살아 있음


def main():
    path, mode = sys.argv[1], sys.argv[2]
    pid = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    F = winsound.SND_FILENAME | winsound.SND_NODEFAULT
    if mode == 'loop':
        winsound.PlaySound(path, F | winsound.SND_ASYNC | winsound.SND_LOOP)
        while pid == 0 or parent_alive(pid):
            time.sleep(0.5)
        winsound.PlaySound(None, 0)
    else:
        winsound.PlaySound(path, F)


if __name__ == '__main__':
    main()
