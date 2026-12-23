from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    code = getattr(exc, "default_code", None) or "error"
    message = "request failed"

    if isinstance(data, dict) and "detail" in data:
        message = str(data["detail"])
        details = {"detail": message}
    elif isinstance(data, dict):
        details = data
        message = "validation failed"
    elif isinstance(data, list):
        details = {"errors": data}
        message = str(data[0]) if data else "request failed"
    else:
        details = {"detail": str(data)}
        message = str(data)

    response.data = {
        "code": code,
        "message": message,
        "details": details,
    }
    return response
