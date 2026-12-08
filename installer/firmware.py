"""Player identity shared by detection and recovery; see SONY_202_PROVENANCE.md."""
import re
from remix import B, require

PLAYER='/system/vendor/sony/bin/HgrmMediaPlayerApp'
ZX300_202_MD5='bc91510ff924d28288986289182dedc2'
ZX300_202_SHA256='b3809b0ed65abe9060fa9f661eeae3b8460efca1bd108427b9aec32a64d5f0a4'
STOCK_ORIGINAL={ZX300_202_MD5,'609961954aed9d7e9fbbd9924be8018c'}
STOCK_PLAYER=STOCK_ORIGINAL|{'f96c52d789ba078d797f417921fa7412'}
W1_PLAYER={'deb923000c89b87c0253d1b866baa9b3','f42a69b4cc8efd6aa2444312edcd5530'}


def accepted(md5,sha256='',base='stock',original=False):
    if base not in ('stock','walkman-one'):return False
    permitted=(STOCK_ORIGINAL if original else STOCK_PLAYER) if base=='stock' else W1_PLAYER
    return md5 in permitted and (md5!=ZX300_202_MD5 or sha256==ZX300_202_SHA256)


def check_player(d,base='stock',original=False,backup=False):
    path=PLAYER+('_vendor' if backup else '')
    parts=d.shell(B+' md5sum '+path).split()
    require(parts and re.fullmatch('[0-9a-f]{32}',parts[0]),'未读取到 Sony 主程序校验值。')
    md5=parts[0];sha=''
    if md5==ZX300_202_MD5:
        fields=d.shell(B+' sha256sum '+path).split();sha=fields[0] if fields else ''
    require(accepted(md5,sha,base,original),'Sony 主程序或原始备份不属于已核验的基础固件；不能强制跳过。')
    return md5
