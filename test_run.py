import run
print('1')
p = run.Pipeline(run.load_settings())
q = p.build_queue(limit=1)
folder = q[0]['folder_name']
path = run.Path(q[0]['folder_path'])
print('Running folder...')
res = p.run_folder(folder, path)
print('Done:', res)
