import pytest
from sqlalchemy.exc import IntegrityError
from app.models import Bookmark


def test_bookmark_requires_existing_user(db_session, sample_opportunity):
    # sample_opportunity is a valid persisted Opportunity fixture.
    # user_id 99999 does not exist, so the user FK must reject this row.
    bookmark = Bookmark(
        user_id=99999,
        opportunity_id=sample_opportunity.id,
    )
    db_session.add(bookmark)
    with pytest.raises(IntegrityError):
        db_session.commit()
