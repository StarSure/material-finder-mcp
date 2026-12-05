"""Read-only MCP search over an explicitly approved materials catalog."""

import json
import logging
import os
import re
import secrets
import unicodedata
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlsplit

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, StrictBool, ValidationError, field_validator
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

HERE = Path(__file__).resolve().parent
CATALOG_PATH = Path(os.environ['MATERIAL_CATALOG']) if os.environ.get('MATERIAL_CATALOG') else None
TOKEN = os.environ.get('MATERIAL_MCP_TOKEN', '')
PUBLIC_HOST = os.environ.get('MATERIAL_MCP_PUBLIC_HOST', '')
LOG = logging.getLogger('material_finder')

Grade = Annotated[int, Field(ge=1, le=6)]
Semester = Literal['上册', '下册']
GRADES = '一二三四五六'
EDITION = re.compile(r'人教(?:pep|新起点)?(?:版)?|(?:北师大|苏教|冀教|青岛|沪教|教科|外研|译林|部编|统编)(?:版)?')
SHARE_HOSTS = {'pan.quark.cn', 'pan.baidu.com', 'www.alipan.com', 'www.aliyundrive.com'}


class Material(BaseModel):
    title: str
    grade: Grade
    subject: str
    semester: Semester
    edition: str
    kind: str
    has_answers: bool | None = None
    keywords: list[str] = Field(default_factory=list)
    share_url: str
    folder: str = ''
    access_code: str = ''
    approved: StrictBool = False
    status: Literal['active', 'expired', 'unknown', 'demo'] = 'unknown'
    verified_on: date | None = None
    expires_on: date | None = None

    @field_validator('share_url')
    @classmethod
    def public_https(cls, value: str) -> str:
        url = urlsplit(value)
        if (url.scheme != 'https' or url.netloc != url.hostname or url.fragment
                or any(char.isspace() for char in value)):
            raise ValueError('请填写标准 HTTPS 分享链接')
        if url.hostname == 'example.invalid' and not url.query:
            return value
        query = parse_qsl(url.query, keep_blank_values=True)
        standard_share = re.fullmatch(r'/s/[A-Za-z0-9_-]+/?', url.path)
        baidu_short = (url.hostname == 'pan.baidu.com' and url.path == '/share/init'
                       and any(key == 'surl' for key, _ in query))
        if (url.hostname not in SHARE_HOSTS or not (standard_share or baidu_short)
                or any(key not in {'pwd', 'passcode', 'surl'}
                       or not re.fullmatch(r'[A-Za-z0-9_-]+', part) for key, part in query)):
            raise ValueError('只支持百度、夸克或阿里云盘的标准分享地址')
        return value

    @field_validator('title', 'subject', 'edition', 'kind', 'folder')
    @classmethod
    def public_text(cls, value: str) -> str:
        if re.search(r'://|www\.|[\r\n]', value, re.IGNORECASE):
            raise ValueError('展示字段只接受纯文字')
        return value

    @field_validator('folder')
    @classmethod
    def share_relative_folder(cls, value: str) -> str:
        if value.startswith(('/', '\\', '~')) or re.match(r'^[A-Za-z]:', value):
            raise ValueError('只填写分享页内的相对目录')
        return value

    @field_validator('access_code')
    @classmethod
    def share_code(cls, value: str) -> str:
        if value and not re.fullmatch(r'[A-Za-z0-9]{3,12}', value):
            raise ValueError('提取码只支持字母和数字')
        return value

class Hit(BaseModel):
    title: str
    grade: Grade
    subject: str
    semester: Semester
    edition: str
    kind: str
    has_answers: bool | None
    share_url: str
    folder: str
    access_code: str
    verified_on: date | None


class SearchResult(BaseModel):
    mode: Literal['demo', 'catalog']
    status: Literal['ok', 'no_match', 'query_required', 'catalog_unavailable']
    results: list[Hit] = Field(default_factory=list)


LOCAL_HOSTS = ['127.0.0.1:*', 'localhost:*', '[::1]:*']
LOCAL_ORIGINS = ['http://127.0.0.1:*', 'http://localhost:*', 'http://[::1]:*']
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=LOCAL_HOSTS + ([PUBLIC_HOST] if PUBLIC_HOST else []),
    allowed_origins=LOCAL_ORIGINS + ([f'https://{PUBLIC_HOST}'] if PUBLIC_HOST else []),
)
server = FastMCP('小学资料查询', stateless_http=True, json_response=True, transport_security=security)


def normalize(text: str) -> str:
    return re.sub(r'[^\w]+', '', unicodedata.normalize('NFKC', text).casefold())



def parse_name(name: str) -> tuple[int | None, str | None, str | None, str | None, bool, str]:
    phrase = unicodedata.normalize('NFKC', name).strip().casefold()
    phrase = re.sub(r'^(?:请|帮我|给我|我想要|我想找|有没有|求一份|找一下|查一下|一份|一套|找|查)+\s*', '', phrase)
    phrase = re.sub(r'([一二三四五六1-6])([上下])册?', r'\1年级\2册', phrase)
    grade_match = re.search(r'([一二三四五六1-6])年级', phrase)
    grade_label = grade_match[1] if grade_match else ''
    grade = None
    if grade_label:
        grade = int(grade_label) if grade_label.isdigit() else GRADES.index(grade_label) + 1
    semester = re.search(r'[上下]册', phrase)
    subject = re.search(r'语文|数学|英语|科学|道德与法治|信息科技', phrase)
    edition = EDITION.search(phrase)
    answers = re.search(r'(?:要|需要|需)?(?:带|含|附|有)(?:参考)?答案(?:的)?|答案版', phrase)
    for match in (grade_match, semester, subject, edition, answers):
        if match:
            phrase = phrase.replace(match[0], ' ', 1)
    phrase = re.sub(r'(网盘链接|领取链接|下载链接|链接|谢谢|可以吗|吗|资料)[\s，。！？]*$', '', phrase.strip())
    return (grade, subject[0] if subject else None, semester[0] if semester else None,
            edition[0] if edition else None, bool(answers), phrase)


def name_terms(text: str) -> list[str]:
    text = unicodedata.normalize('NFKC', text)
    text = re.sub(r'(期[中末])(?:考试|测试|检测)?(?:试)?卷', r'\1 卷', text)
    text = text.replace('试卷', '卷')
    return [term for word in re.findall(r'\w+', text) if (term := normalize(word))]


def read_catalog(path: Path) -> list[Material]:
    rows = json.loads(path.read_bytes())
    if not isinstance(rows, list):
        raise ValueError('catalog must be an array')
    materials = []
    for row in rows:
        try:
            materials.append(Material.model_validate(row))
        except ValidationError:
            continue
    if rows and not materials:
        raise ValueError('catalog has no valid records')
    if len(materials) < len(rows):
        LOG.warning('跳过 %d 条不符合目录格式的记录', len(rows) - len(materials))
    return materials


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def search_materials(
    name: Annotated[str, Field(max_length=160)] = '',
    keywords: Annotated[str, Field(max_length=120)] = '',
    grade: Grade | None = None,
    subject: str | None = None,
    semester: Semester | None = None,
    edition: str | None = None,
    needs_answers: bool | None = None,
    limit: Annotated[int, Field(ge=1, le=10)] = 5,
) -> SearchResult:
    """直接输入资料名称，如“五年级上册人教版数学期末卷（带答案）”，查已有分享。"""
    mode = 'catalog' if CATALOG_PATH else 'demo'
    parsed_grade, parsed_subject, parsed_semester, parsed_edition, parsed_answers, remainder = parse_name(name)
    grade = grade or parsed_grade
    subject = subject or parsed_subject
    semester = semester or parsed_semester
    edition = edition or parsed_edition
    needs_answers = needs_answers is True or parsed_answers
    terms = name_terms(f'{remainder} {keywords}')
    wanted_subject = normalize(subject or '')
    wanted_edition = normalize(edition or '').removesuffix('版')
    if not any((terms, grade, wanted_subject, semester, wanted_edition)):
        return SearchResult(mode=mode, status='query_required')

    path = CATALOG_PATH or HERE / 'catalog.example.json'
    try:
        materials = read_catalog(path)
    except (OSError, ValueError) as exc:
        LOG.error('无法读取资料目录 (%s)', type(exc).__name__)
        return SearchResult(mode=mode, status='catalog_unavailable')

    today = date.today()
    required_status = 'active' if CATALOG_PATH else 'demo'
    matches = []
    for row in materials:
        if not row.approved or row.status != required_status:
            continue
        if CATALOG_PATH and (not row.verified_on or row.verified_on > today
                             or urlsplit(row.share_url).hostname not in SHARE_HOSTS):
            continue
        if row.expires_on and row.expires_on < today:
            continue
        if (grade and row.grade != grade) or (semester and row.semester != semester):
            continue
        if wanted_subject and wanted_subject != normalize(row.subject):
            continue
        if wanted_edition and wanted_edition != normalize(row.edition).removesuffix('版'):
            continue
        if needs_answers and row.has_answers is not True:
            continue
        title = normalize(row.title.replace('试卷', '卷'))
        searchable = ' '.join(normalize(part.replace('试卷', '卷'))
                              for part in (row.title, row.kind, *row.keywords))
        if all(term in searchable for term in terms):
            score = sum(len(term) for term in terms if term in title)
            matches.append((score, row))

    matches.sort(key=lambda item: (item[0], item[1].verified_on or date.min), reverse=True)
    hits = [Hit.model_validate(row.model_dump()) for _, row in matches[:limit]]
    return SearchResult(mode=mode, status='ok' if hits else 'no_match', results=hits)


mcp_app = server.streamable_http_app()


async def app(scope, receive, send):
    if scope['type'] == 'http' and TOKEN:
        provided = Headers(scope=scope).get('authorization', '')
        if not secrets.compare_digest(provided.encode(), f'Bearer {TOKEN}'.encode()):
            await JSONResponse({'error': 'unauthorized'}, status_code=401,
                               headers={'WWW-Authenticate': 'Bearer'})(scope, receive, send)
            return
    await mcp_app(scope, receive, send)


if __name__ == '__main__':
    import uvicorn

    uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('MATERIAL_MCP_PORT', '8765')))
