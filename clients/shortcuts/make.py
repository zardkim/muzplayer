#!/usr/bin/env python3
"""Makes the Siri shortcuts (iPhone, iPad, Mac, Apple Watch, HomePod) as unsigned plists in
unsigned/. Each one asks, when it is added, for the server's address, an API token and (optional)
the device to play on, and calls POST /api/v1/remote/siri, which answers with a sentence to say.

Nothing private is in the files: the address and the token are the person's answers at import.
Apple only opens signed shortcuts: sign them on a Mac with sign.sh (they land next to this file).

    python3 clients/shortcuts/make.py
"""

import plistlib
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "unsigned"
OBJ = "￼"  # where a variable sits in a text
FAILED = "muzplayer 서버에 연결하지 못했습니다. 단축어의 서버 주소와 API 토큰을 확인하세요. 서버 응답: "

# name (= what you say to Siri), command, asks what to play
SHORTCUTS = [
    ("뮤즈 틀어줘", "play", True),
    ("뮤즈 멈춰", "pause", False),
    ("뮤즈 다음 곡", "next", False),
    ("뮤즈 이전 곡", "prev", False),
    ("지금 무슨 노래야", "now", False),
]


def uid(name: str, part: str) -> str:
    """The same each time (the files don't change when made again)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"muzplayer-shortcut/{name}/{part}")).upper()


def output(action_uuid: str, name: str) -> dict:
    return {"OutputName": name, "OutputUUID": action_uuid, "Type": "ActionOutput"}


def text(string: str, refs: dict[int, dict] | None = None) -> dict:
    """A text with variables at the given positions (each position holds OBJ)."""
    value: dict = {"string": string}
    if refs:
        value["attachmentsByRange"] = {f"{{{at}, 1}}": ref for at, ref in refs.items()}
    return {"Value": value, "WFSerializationType": "WFTextTokenString"}


def field(key: str, value: dict) -> dict:
    return {"WFItemType": 0, "WFKey": text(key), "WFValue": value}


def fields(items: list[dict]) -> dict:
    return {"Value": {"WFDictionaryFieldValueItems": items}, "WFSerializationType": "WFDictionaryFieldValue"}


def action(ident: str, **params) -> dict:
    return {"WFWorkflowActionIdentifier": f"is.workflow.actions.{ident}", "WFWorkflowActionParameters": params}


def replace(action_uuid: str, source: dict, find: str, to: str) -> dict:
    """Replace Text with a regular expression, on another action's output."""
    return action(
        "text.replace",
        UUID=action_uuid,
        WFInput=text(OBJ, {0: source}),
        WFReplaceTextFind=find,
        WFReplaceTextReplace=to,
        WFReplaceTextRegularExpression=True,
        WFReplaceTextCaseSensitive=False,
    )


def shortcut(name: str, command: str, ask: bool) -> dict:
    server, token, device, got, value, branch = (uid(name, p) for p in ("server", "token", "device", "got", "value", "branch"))
    tidy, base = uid(name, "tidy"), uid(name, "base")
    actions = [
        action("comment", WFCommentActionText=f"muzplayer · {name}\n설치할 때 물어본 서버 주소·토큰·기기를 바꾸려면 아래 세 텍스트를 고칩니다."),
        # 1-3: answered when the shortcut is added (WFWorkflowImportQuestions below)
        action("gettext", UUID=server, CustomOutputName="서버 주소", WFTextActionText="https://music.example.com"),
        action("gettext", UUID=token, CustomOutputName="API 토큰", WFTextActionText="muz_"),
        action("gettext", UUID=device, CustomOutputName="기기 이름", WFTextActionText=""),
        # the address as people type it: spaces, a slash or /api/v1 at the end, no https://
        # ("https://x/" would call //api/v1/... and get 405, "https://x/api/v1" a 404)
        replace(tidy, output(server, "서버 주소"), r"\s+|(/api(/v1)?)?/*$", ""),
        replace(base, output(tidy, "Updated Text"), r"^(?!https?://)", "https://"),
    ]
    body = [
        field("command", text(command)),
        field("device", text(OBJ, {0: output(device, "기기 이름")})),
        field("lang", text("ko")),
    ]
    if ask:
        what = uid(name, "what")
        actions.append(action("ask", UUID=what, WFAskActionPrompt="무엇을 틀까요?", WFInputType="Text"))
        body.insert(1, field("q", text(OBJ, {0: output(what, "Provided Input")})))
    actions += [
        action(
            "downloadurl",
            UUID=got,
            WFURL=text(f"{OBJ}/api/v1/remote/siri", {0: output(base, "Updated Text")}),
            WFHTTPMethod="POST",
            WFHTTPBodyType="JSON",
            ShowHeaders=True,
            WFHTTPHeaders=fields([field("Authorization", text(f"Bearer {OBJ}", {7: output(token, "API 토큰")}))]),
            WFJSONValues=fields(body),
        ),
        action("getvalueforkey", UUID=value, WFDictionaryKey="say"),
        # the server always answers with `say`; without it the address or the token is wrong
        action(
            "conditional",
            GroupingIdentifier=branch,
            WFControlFlowMode=0,
            WFCondition=100,  # has any value
            WFInput={"Type": "Variable", "Variable": {"Value": output(value, "Dictionary Value"), "WFSerializationType": "WFTextTokenAttachment"}},
        ),
        action("showresult", Text=text(OBJ, {0: output(value, "Dictionary Value")})),
        action("conditional", GroupingIdentifier=branch, WFControlFlowMode=1),
        # what the server said (not_authenticated: the token; not_found: the address or a server before 0.85.9)
        action("showresult", Text=text(FAILED + OBJ, {len(FAILED): output(got, "Contents of URL")})),
        action("conditional", GroupingIdentifier=branch, WFControlFlowMode=2),
    ]
    return {
        "WFWorkflowActions": actions,
        "WFWorkflowClientVersion": "2700.0.4",
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 59790, "WFWorkflowIconStartColor": 4282601983},  # music note, red
        "WFWorkflowImportQuestions": [
            {"ActionIndex": 1, "Category": "Parameter", "DefaultValue": "https://music.example.com", "ParameterKey": "WFTextActionText", "Text": "muzplayer 서버 주소 (예: https://music.example.com 또는 http://192.168.0.10:18150)"},
            {"ActionIndex": 2, "Category": "Parameter", "DefaultValue": "muz_", "ParameterKey": "WFTextActionText", "Text": "API 토큰 (muzplayer 설정 → 외부 연동 → API 토큰에서 만든 muz_… 값)"},
            {"ActionIndex": 3, "Category": "Parameter", "DefaultValue": "", "ParameterKey": "WFTextActionText", "Text": "재생할 기기 이름 (비워 두면 가장 최근에 쓴 기기. 예: Mac 앱, iPhone Safari)"},
        ],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowName": name,
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowTypes": [],
    }


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, command, ask in SHORTCUTS:
        path = OUT / f"{name}.shortcut"
        path.write_bytes(plistlib.dumps(shortcut(name, command, ask), fmt=plistlib.FMT_XML))
        print(path.relative_to(HERE.parent.parent))


if __name__ == "__main__":
    main()
