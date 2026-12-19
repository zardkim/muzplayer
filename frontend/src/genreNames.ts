import { i18n } from './i18n'

// The genres' Korean names (the server's genre_dict.GENRES; genres are named in English), and how a
// genre is shown: "팝(Pop)" in Korean, "Pop(팝)" in English; one the server doesn't know as tagged.
const KO: Record<string, string> = {
  Ballad: '발라드', Dance: '댄스', Pop: '팝', Rock: '록', 'Hip-Hop': '힙합', 'R&B': '알앤비', Trot: '트로트', Folk: '포크',
  'New Age': '뉴에이지', Electronic: '일렉트로닉', Indie: '인디', Carol: '캐롤', Classical: '클래식', Metal: '메탈',
  Country: '컨트리', 'J-Pop': '제이팝', Jazz: '재즈', 'Spoken Word': '낭독', Blues: '블루스', Kids: '동요', Gugak: '국악',
  World: '월드뮤직', Reggae: '레게', Latin: '라틴', 'Sound Clip': '사운드 클립',
}

export function genreLabel(name: string): string {
  const ko = KO[name]
  if (!ko) return name
  return i18n.global.locale.value === 'ko' ? `${ko}(${name})` : `${name}(${ko})`
}

/** Whether a search finds the genre: by its English or Korean name. */
export const genreText = (name: string) => `${name} ${KO[name] ?? ''}`
