"""book details: Audiobookshelf's tags, release date, every series, explicit/abridged; when a
book was started and finished

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0046'
down_revision: str | None = '0045'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('books', sa.Column('tags', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('books', sa.Column('published_date', sa.String(32), nullable=False, server_default=''))
    op.add_column('books', sa.Column('more_series', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('books', sa.Column('explicit', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('books', sa.Column('abridged', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('book_progress', sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('book_progress', sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True))
    # what is known: a finished book was finished by its last save at the latest
    op.execute('UPDATE book_progress SET finished_at = updated_at WHERE finished')


def downgrade() -> None:
    for col in ('finished_at', 'started_at'):
        op.drop_column('book_progress', col)
    for col in ('abridged', 'explicit', 'more_series', 'published_date', 'tags'):
        op.drop_column('books', col)
