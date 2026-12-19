from django.http import HttpResponseForbidden


class PharmacyAdminAccessMiddleware:
    """
    Restrict Django Admin to authenticated Pharmacy Admin accounts.
    Django Admin's own permission checks still enforce is_staff.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.path.startswith("/admin/")
            and request.user.is_authenticated
            and not request.user.is_pharmacy_admin
        ):
            return HttpResponseForbidden(
                "You are not authorized to access Django Admin."
            )

        return self.get_response(request)
