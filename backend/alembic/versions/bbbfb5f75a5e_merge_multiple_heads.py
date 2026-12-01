"""merge multiple heads

Revision ID: bbbfb5f75a5e
Revises: c4a91f7e2d60, f1a2b3c4d5e6
Create Date: 2026-11-29 15:25:29.867783

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bbbfb5f75a5e'
down_revision: Union[str, Sequence[str], None] = ('c4a91f7e2d60', 'f1a2b3c4d5e6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
