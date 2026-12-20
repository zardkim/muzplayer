"""genre names: each genre once, named in English and Korean (genre_dict.py)

The genres were the tags as written ("R&B, POP", "알앤비/소울", "팝 > 발라드 (Ballad)"); each is now
split and filed under one of genre_dict.GENRES, the songs keeping their genres' order. No new scan
is needed: the names already read are enough.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app import genre_dict


revision: str = '0045'
down_revision: str | None = '0044'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('genres', sa.Column('name_ko', sa.String(200), nullable=True))
    op.add_column('genres', sa.Column('slug', sa.String(40), nullable=True))
    op.add_column('genres', sa.Column('sort', sa.SmallInteger(), nullable=True))
    op.create_unique_constraint('uq_genres_slug', 'genres', ['slug'])
    op.add_column('track_genres', sa.Column('position', sa.SmallInteger(), nullable=False, server_default='0'))

    db = op.get_bind()
    old = dict(db.execute(sa.text('SELECT id, name FROM genres')).all())
    aliases = dict(db.execute(sa.text("SELECT name, target FROM name_aliases WHERE kind = 'genre'")).all())
    songs: dict[int, list[int]] = {}
    for track_id, genre_id in db.execute(sa.text('SELECT track_id, genre_id FROM track_genres ORDER BY track_id, genre_id')):
        songs.setdefault(track_id, []).append(genre_id)

    by_name = {name: gid for gid, name in old.items()}
    named: set[str] = set()

    def genre(name: str) -> int:
        slug, ko, sort = genre_dict.info(name)
        if name not in by_name:
            by_name[name] = db.execute(sa.text('INSERT INTO genres (name) VALUES (:n) RETURNING id'), {'n': name}).scalar_one()
        if slug and name not in named:  # once per genre (not once per song: slow on a big library)
            named.add(name)
            db.execute(sa.text('UPDATE genres SET name_ko = :k, slug = :s, sort = :o WHERE id = :i'),
                       {'k': ko, 's': slug, 'o': sort, 'i': by_name[name]})
        return by_name[name]

    split = {gid: genre_dict.names(name, aliases) for gid, name in old.items()}
    rows = []
    for track_id, gids in songs.items():
        ids: list[int] = []
        for gid in gids:
            for name in split[gid]:
                if (new := genre(name)) not in ids:
                    ids.append(new)
        rows += [{'t': track_id, 'g': g, 'p': i} for i, g in enumerate(ids)]
    db.execute(sa.text('DELETE FROM track_genres'))
    if rows:
        db.execute(sa.text('INSERT INTO track_genres (track_id, genre_id, position) VALUES (:t, :g, :p)'), rows)
    db.execute(sa.text('DELETE FROM genres g WHERE NOT EXISTS (SELECT 1 FROM track_genres t WHERE t.genre_id = g.id)'))

    # smart playlists' and tastes' genres are kept by name: the new names
    def rename(value):
        if isinstance(value, str):
            new = genre_dict.names(value, aliases)
            return new[0] if new else value
        return value

    for uid, taste in db.execute(sa.text('SELECT id, taste FROM users WHERE taste IS NOT NULL')).all():
        if not isinstance(taste, dict):
            continue
        changed = {k: list(dict.fromkeys(rename(v) for v in taste.get(k) or [])) for k in ('genres', 'exclude_genres') if taste.get(k)}
        if changed:
            db.execute(sa.text('UPDATE users SET taste = :t WHERE id = :i').bindparams(sa.bindparam('t', type_=sa.JSON)),
                       {'t': {**taste, **changed}, 'i': uid})


def downgrade() -> None:
    op.drop_column('track_genres', 'position')
    op.drop_constraint('uq_genres_slug', 'genres', type_='unique')
    op.drop_column('genres', 'sort')
    op.drop_column('genres', 'slug')
    op.drop_column('genres', 'name_ko')
