from functools import wraps

from django.core.exceptions import PermissionDenied


def pharmacy_admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_pharmacy_admin:
            raise PermissionDenied(
                "Only pharmacy administrators can access this module."
            )
        return view_func(request, *args, **kwargs)

    return wrapper
