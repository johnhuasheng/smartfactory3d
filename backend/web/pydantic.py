"""网页在线版使用的精简替身：实现请求体模型所需的类型转换与范围校验。"""
from __future__ import annotations

import types
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

MISSING = object()


class ValidationError(ValueError):
    pass


class FieldInfo:
    def __init__(self, default, ge, le, max_length) -> None:
        self.default, self.ge, self.le, self.max_length = default, ge, le, max_length

    def check(self, name: str, v: Any) -> None:
        if (self.ge is not None and v < self.ge or self.le is not None and v > self.le
                or self.max_length is not None and len(v) > self.max_length):
            raise ValidationError(f"{name} 超出允许范围")


def Field(default: Any = MISSING, *, ge=None, le=None, max_length=None) -> Any:
    return FieldInfo(default, ge, le, max_length)


def convert(tp: Any, v: Any, text: bool = False) -> Any:
    """按类型注解转换；text 表示来自路径或查询串的文本。"""
    origin = get_origin(tp)
    if origin is Literal:
        if v in get_args(tp):
            return v
    elif origin in (Union, types.UnionType):
        for t in get_args(tp):              # 类型完全一致的优先，避免 1 被当成 True
            if type(v) is t:
                return v
        for t in get_args(tp):
            try:
                return convert(t, v, text)
            except ValidationError:
                pass
    elif origin is dict:
        if isinstance(v, dict):
            k, t = get_args(tp)
            return {convert(k, a): convert(t, b) for a, b in v.items()}
    elif tp is type(None):
        if v is None:
            return v
    elif isinstance(tp, type) and issubclass(tp, BaseModel):
        if isinstance(v, dict):
            return tp(**v)
    elif tp is bool:
        if isinstance(v, bool):
            return v
        if v in (0, 1):
            return bool(v)
    elif tp is str:
        if isinstance(v, str):
            return v
    elif tp in (int, float):
        try:
            n = float(v) if isinstance(v, (int, float, str)) else None
            if n is not None and (tp is float or n == int(n)):
                return tp(n)
        except (ValueError, OverflowError):
            pass
    raise ValidationError("参数类型不正确")


class BaseModel:
    def __init__(self, **data: Any) -> None:
        for name, tp in get_type_hints(type(self)).items():
            d = getattr(type(self), name, MISSING)
            info = d if isinstance(d, FieldInfo) else FieldInfo(d, None, None, None)
            if name in data:
                v = convert(tp, data[name])
                info.check(name, v)
            elif info.default is MISSING:
                raise ValidationError(f"缺少参数 {name}")
            else:
                v = info.default
            setattr(self, name, v)
