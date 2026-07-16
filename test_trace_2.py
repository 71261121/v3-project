import sys
import threading
import time
import run
import traceback

def dump_stacks():
    time.sleep(5)
    print('=== STACK TRACE ===')
    for thread_id, frame in sys._current_frames().items():
        print(f'Thread {thread_id}:')
        traceback.print_stack(frame)
    print('===================')
    sys.exit(1)

t = threading.Thread(target=dump_stacks)
t.daemon = True
t.start()

p = run.Pipeline(run.load_settings())
q = p.build_queue(limit=1)
p.run_folder(q[0]['folder_name'], run.Path(q[0]['folder_path']))
