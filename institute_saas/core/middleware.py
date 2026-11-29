from core.models import InstituteMembership
from billing.models import InstituteModuleConfig


class TenantContextMiddleware:
    """Resolve the logged-in user's active institute, membership, subscription, and modules."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.institute = None
        request.membership = None
        request.subscription = None
        request.enabled_module_keys = set()
        request.user_institutes = []

        if request.user.is_authenticated:
            memberships = list(
                InstituteMembership.objects.select_related(
                    'institute', 'institute__subscription', 'institute__subscription__plan'
                )
                .filter(user=request.user, is_active=True, institute__is_active=True)
                .order_by('joined_at')
            )
            request.user_institutes = [m.institute for m in memberships]

            if memberships:
                selected_id = request.session.get('active_institute_id')
                active_membership = next(
                    (m for m in memberships if m.institute_id == selected_id),
                    memberships[0],
                )
                request.session['active_institute_id'] = active_membership.institute_id
                request.membership = active_membership
                request.institute = active_membership.institute
                request.subscription = getattr(request.institute, 'subscription', None)
                request.enabled_module_keys = set(
                    InstituteModuleConfig.objects.filter(
                        institute=request.institute, is_enabled=True, module__is_active=True
                    ).values_list('module__key', flat=True)
                )

        return self.get_response(request)
