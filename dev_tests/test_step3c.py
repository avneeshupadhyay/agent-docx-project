from dotenv import load_dotenv
load_dotenv()
from agent import plan, execute, reflect, revise

req = (
    "We need something for our new internal AI agent tool before Friday's "
    "stakeholder review, but I'm not sure if it should be a proposal or a "
    "spec, and we haven't finalized the budget or timeline yet -- just make "
    "something reasonable that covers both the business case and the "
    "technical approach."
)

p = plan(req)
print("Document type:", p.document_type)
print("Assumptions:", p.assumptions)

sections = execute(req, p)
r = reflect(req, sections)
print("\nis_complete:", r.is_complete)
print("missing_points:", r.missing_points)
print("notes:", r.notes)

if not r.is_complete:
    sections = revise(req, p, sections, r)
    print("\nRevised sections after gap-fixing.")