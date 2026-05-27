"""Skill Registry validation — zero-runtime, metadata only.

Usage:
  python scripts/check_skill_registry.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.skills.registry import load_skill_specs, list_skills, validate_skill_specs


def main():
    errors = validate_skill_specs()
    skills = list_skills()

    print("Skill Registry Check")
    print(f"{'='*80}")
    print(f"{'skill_id':<25} {'workflows':<30} {'dangerous':<15} {'confirm':<8} {'evals'}")
    print("-" * 80)

    for s in sorted(skills, key=lambda x: x.skill_id):
        wf = ", ".join(s.workflows[:2])
        dt = ", ".join(s.dangerous_tools[:2]) or "-"
        cf = "yes" if s.requires_confirmation else "no"
        ev = ", ".join(s.related_eval_suites[:2])
        print(f"  {s.skill_id:<23} {wf:<30} {dt:<15} {cf:<8} {ev}")

    print(f"\nTotal skills: {len(skills)}")
    print(f"Validation errors: {len(errors)}")
    if errors:
        for e in errors:
            print(f"  ERROR: {e}")
        sys.exit(1)
    else:
        print("All skill specs valid.")
        sys.exit(0)


if __name__ == "__main__":
    main()
