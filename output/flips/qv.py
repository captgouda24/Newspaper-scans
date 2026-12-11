import sys, importlib.util
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("newspaper_queue_view","/home/user/ns-main/scripts/queue_view.py")
m=importlib.util.module_from_spec(spec); sys.modules["newspaper_queue_view"]=m; spec.loader.exec_module(m)
Q="/tmp/claude-0/s/436876487249/scratchpad/ksmap/q"
def vp(rel): return m.view_path(Q+"/"+rel)
