from datetime import datetime, timezone
from typing import Optional, Tuple


def get_current_utc_time() -> datetime:
    """
    获取带时区信息的当前UTC时间
    替代 datetime.utcnow()，解决时区隐患
    
    Returns:
        带有时区信息的 datetime 对象
    """
    return datetime.now(timezone.utc)


def validate_latitude(latitude: Optional[float]) -> Tuple[bool, str]:
    """
    验证纬度是否合法
    
    Args:
        latitude: 纬度值 (-90 到 90 之间)
    
    Returns:
        (是否合法, 错误信息)
    """
    if latitude is None:
        return False, "纬度不能为空"
    
    try:
        lat = float(latitude)
    except (TypeError, ValueError):
        return False, f"纬度格式错误: {latitude}"
    
    if not (-90.0 <= lat <= 90.0):
        return False, f"纬度值超出有效范围 (-90 到 90): {lat}"
    
    return True, ""


def validate_longitude(longitude: Optional[float]) -> Tuple[bool, str]:
    """
    验证经度是否合法
    
    Args:
        longitude: 经度值 (-180 到 180 之间)
    
    Returns:
        (是否合法, 错误信息)
    """
    if longitude is None:
        return False, "经度不能为空"
    
    try:
        lon = float(longitude)
    except (TypeError, ValueError):
        return False, f"经度格式错误: {longitude}"
    
    if not (-180.0 <= lon <= 180.0):
        return False, f"经度值超出有效范围 (-180 到 180): {lon}"
    
    return True, ""


def validate_coordinates(latitude: Optional[float], longitude: Optional[float]) -> Tuple[bool, str]:
    """
    验证经纬度坐标是否合法
    
    Args:
        latitude: 纬度值
        longitude: 经度值
    
    Returns:
        (是否合法, 错误信息)
    """
    lat_valid, lat_msg = validate_latitude(latitude)
    if not lat_valid:
        return False, lat_msg
    
    lon_valid, lon_msg = validate_longitude(longitude)
    if not lon_valid:
        return False, lon_msg
    
    return True, ""
