"""Read-only classification for a prospective public Windows front end.

The caller supplies normalized observations of ONE player and an independently
trusted catalogue. Never build the catalogue from the attached drive. A missing
observation is None. An empty tuple means the host finished that inventory and
found nothing. Any unaccounted marker, request, failed transaction or conflicting
journal belongs in unresolved, including those outside the RX namespace.

For an upgrade, expected comes from an independently verified local record.
On a replacement PC, a separate recovery process may reconstruct that record
from verified private installation evidence on the player and a trusted
release manifest. The original PC's logs are not required in that case.
This classifier does not perform reconstruction. Never copy observed into
expected. Both history digests cover the full retained history. The host must
validate RX1/RXR1 structure, their nonce and manifest binding, and hash the
actual backup files before supplying the corresponding digests.
No raw serial, request, nonce, path or backup is returned to the UI. A match
only identifies the source. It cannot authorize installation, transfer or
recovery, and does not replace the device-side checks.
"""
from dataclasses import dataclass, field
import re
from typing import Mapping, Optional, Sequence, Tuple

if __package__:
    from .first_install.layout import MODEL_IDS
else:
    from first_install.layout import MODEL_IDS


# Match tools/native_recovery.py and the distinct stock contract in
# tools/unified_windows.py. Neither list supplies trusted hash values.
COMMON = frozenset((
    "/system/bin/fwpchk", "/system/bin/nvpflag", "/system/bin/nvpstr",
    "/system/vendor/sony/bin/HgrmMediaPlayerApp",
    "/system/vendor/sony/plugins/platforms/libqeglfs.so",
    "/system/vendor/sony/lib/libSoundServiceFw.so",
    "/system/vendor/sony/lib/libBtMw.so",
))
NORMAL = COMMON | {"/emmc@bootimg", "/system/xbin/busybox"}
STOCK = COMMON | {"/system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg"}
RECOVERY = frozenset((
    "/emmc@recovery", "/xbin/busybox", "/bin/nvpflag", "/bin/nvpstr",
    "/bin/fwpchk", "/install_update_script/icx_start_update.sh",
))


@dataclass(frozen=True)
class Source:
    """A reviewed per-model interface set. No real routes are enabled here."""
    model_id: str
    kind: str  # stock or installed
    normal: Mapping[str, str]
    recovery: Mapping[str, str]
    system_bytes: int
    checks_sha256: Optional[str] = None  # public installed file checksum list


@dataclass(frozen=True)
class Binding:
    """Host-private evidence for one previously verified installation."""
    model_id: str
    package_id: str
    usb_serial_sha256: str
    device_sha256: str
    history_sha256: str
    installed_receipt_sha256: str
    checks_sha256: str
    request_sha256: str
    result_sha256: str
    backup_inventory_sha256: str


@dataclass(frozen=True)
class Facts:
    device_count: int
    model_id: str
    product: str
    intent: Optional[str] = None  # none, recorded (verified active intent), or unresolved
    unresolved: Optional[Tuple[str, ...]] = None
    retained_ids: Optional[Tuple[str, ...]] = None  # completed RX ids only
    boot_model_id: Optional[str] = None
    normal: Mapping[str, str] = field(default_factory=dict)
    recovery: Mapping[str, str] = field(default_factory=dict)
    system_bytes: Optional[int] = None
    observed: Optional[Binding] = None
    expected: Optional[Binding] = None
    previous_id: Optional[str] = None
    previous_state: Optional[str] = None
    host_confirmed_sha256: Optional[str] = None


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    recognized_model: bool
    possible_stock: bool
    backup_policy: str

    @property
    def source_verified(self) -> bool:
        return self.status == "installed_source_known"

    @property
    def route_verified(self) -> bool:
        # This classifier never verifies a target package or a transfer plan.
        return False

    @property
    def can_write(self) -> bool:
        return False


def _digest(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def classify(facts: Facts, catalogue: Sequence[Source], *,
             backup_choice: str = "full") -> Decision:
    """Only pass explicit-skip for the current user's deliberate selection.

    The policy describes a new request only. Existing transactions keep their
    recorded policy; a status/reconcile decision never changes them.
    """
    recognized = isinstance(facts.model_id, str) and facts.model_id in MODEL_IDS
    policy = "explicit-skip" if backup_choice == "explicit-skip" else "full"

    def result(status, reason, possible_stock=False):
        return Decision(status, reason, recognized, possible_stock, policy)

    if facts.intent == "recorded":
        return result("status_only", "已记录启动意图，只能查询原事务，不可再次启动更新。")
    if facts.intent != "none" or facts.unresolved != ():
        return result("reconcile", "尚未排除未决事务或记录冲突，请保留现场并核对。")
    if type(facts.device_count) is not int or facts.device_count != 1:
        return result("needs_preparation", "请确认只连接了一台播放器。")
    if not recognized or facts.product != MODEL_IDS[facts.model_id]:
        return result("unsupported", "物理型号未知或与产品名称不一致。")
    if facts.boot_model_id is not None and facts.boot_model_id != facts.model_id:
        return result("unsupported", "USB 与启动环境的机型不一致。")
    if backup_choice not in ("full", "explicit-skip"):
        return result("needs_preparation", "备份选项无效，默认需要完整系统备份。")
    history = facts.retained_ids
    if history is None:
        return result("needs_preparation", "缺少完整的事务清单，无法判断安装状态。")
    if (not isinstance(history, tuple) or
            any(not isinstance(i, str) or not re.fullmatch("[0-9a-f]{16}", i) for i in history)
            or len(set(history)) != len(history)):
        return result("reconcile", "事务编号格式异常或存在重复记录。")
    if not history and any(v is not None for v in (
            facts.expected, facts.observed, facts.previous_id,
            facts.previous_state, facts.host_confirmed_sha256)):
        return result("reconcile", "未找到与已有安装证据对应的事务，不能按原厂首装处理。")
    if history and (facts.previous_id not in history or facts.previous_state != "committed"):
        return result("reconcile", "前驱事务缺失或尚未提交。")
    kind = "installed" if history else "stock"
    routes = [s for s in catalogue if s.model_id == facts.model_id and s.kind == kind]
    if not routes:
        return result("unsupported", "可识别此机型，但清单没有相应的已验证来源。", not history)
    if facts.boot_model_id is None or facts.system_bytes is None or not facts.normal or not facts.recovery:
        return result("needs_preparation", "还需核对启动机型、系统分区及正常和恢复环境的接口。", not history)
    if history:
        live = facts.observed
        if live is None or facts.expected is None:
            return result("needs_preparation", "缺少现场证据或经过验证的本机前驱记录。")
        if (not isinstance(live, Binding) or not isinstance(facts.expected, Binding) or
                live.model_id != facts.model_id or live.package_id != facts.previous_id or
                live != facts.expected or
                not all(_digest(v) for k, v in vars(live).items() if k.endswith("_sha256")) or
                facts.host_confirmed_sha256 != live.result_sha256):
            return result("reconcile", "逐机身份、历史、回执、备份或安装清单不匹配。")
    required = NORMAL if history else STOCK
    matches = [
        s for s in routes if required <= s.normal.keys() and RECOVERY <= s.recovery.keys()
        and all(_digest(h) for h in (*s.normal.values(), *s.recovery.values()))
        and type(s.system_bytes) is type(facts.system_bytes) is int
        and s.system_bytes == facts.system_bytes == 838860800
        and s.normal == facts.normal and s.recovery == facts.recovery
        and s.checks_sha256 == (facts.observed.checks_sha256 if history else None)
    ]
    if len(matches) != 1:
        return result("unsupported", "接口、分区或软件来源未唯一匹配可信兼容清单。")
    if not history:
        return result("needs_preparation", "可能为原厂系统，仍须独立首装核验。", True)
    return result("installed_source_known", "已匹配已装来源，尚未核验目标包和本轮安装条件。")
