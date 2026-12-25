from uuid import uuid4
from agrogami.config import Settings
from agrogami.synthetic.identities import DEMO_APPLICANTS
from agrogami.ui.app import local_applicants


def test_extra_applicant_is_absent_by_default_and_outside_local_demo_mode():
    extra = f"Invented local applicant|{uuid4()}"
    assert local_applicants(Settings(_env_file=None, local_demo_mode=True)) == DEMO_APPLICANTS
    assert local_applicants(Settings(_env_file=None, local_demo_mode=False, ui_local_applicant=extra)) == DEMO_APPLICANTS


def test_extra_applicant_is_added_in_local_demo_mode():
    identifier = uuid4()
    applicants = local_applicants(Settings(_env_file=None, local_demo_mode=True,
                                           ui_local_applicant=f"Invented local applicant|{identifier}"))
    assert applicants == DEMO_APPLICANTS | {"Invented local applicant": identifier}
