"""`GET /api/license`：这台机器今天的档位，以及**为什么**（失败可见化）。

判定点落回 FREE 有七种原因（没文件/坏文件/公钥没配/签名错/非本机/过期/本来就 free），
对作者它们该是**一句人话**，不是一个静默的功能消失——静默降级正是本仓反复钉的那种错
（v4.7 撤掉的"点了没反应"、L0-7 的索引静默不刷新，同一族）。
界面消费点今天只有这一个端点自己（设置面板的落点还欠着：L1-9 那两颗之一）；
先把事实说得出、测得到，面板接线是它自己的刀。

⚠️ 这个端点是**判定点的元信息**，不挂 `require_feature`——按档位拦"查自己档位"的请求
是循环定义。它也**不返回任何秘密**：邮箱已脱敏，设备序列号只回"本机认得出认不出"。
"""

from fastapi import APIRouter, Depends

from app.api.deps import TokenUser, get_current_user
from app.core.license import license_status
from app.schemas.base import ApiResponse

router = APIRouter()


@router.get("/license")
def read_license_status(current_user: TokenUser = Depends(get_current_user)) -> ApiResponse:
    return ApiResponse(success=True, data=license_status())
