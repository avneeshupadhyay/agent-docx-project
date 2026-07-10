from dotenv import load_dotenv
load_dotenv()
from agent import plan, execute

req = "Create meeting minutes for our weekly engineering standup"
p = plan(req)
sections = execute(req, p)
for s in sections:
    print("---", s.section_heading, "---")
    print(s.body[:200], "...")
    print()