import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from core import Project
if len(sys.argv)!=3 or not Path(sys.argv[1]).is_file():
    sys.exit('Usage: Export.cmd project.printdesk output_folder')
pr=Project(sys.argv[1])
out,n=pr.export(sys.argv[2],print)
print(out,n)
