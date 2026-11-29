from django.utils import timezone
from workspace.models import CustomNeed


def saas_context(request):
    institute = getattr(request, 'institute', None)
    custom_needs_nav = []
    top_pinned_needs = []
    if institute and 'custom_needs' in getattr(request, 'enabled_module_keys', set()):
        custom_needs_nav = list(
            CustomNeed.objects.filter(institute=institute, is_active=True).order_by('name')[:10]
        )
        top_pinned_needs = [n for n in custom_needs_nav if n.pin_to_top][:6]

    today = timezone.localdate()
    return {
        'active_institute': institute,
        'active_membership': getattr(request, 'membership', None),
        'active_subscription': getattr(request, 'subscription', None),
        'enabled_module_keys': getattr(request, 'enabled_module_keys', set()),
        'user_institutes': getattr(request, 'user_institutes', []),
        'custom_needs_nav': custom_needs_nav,
        'top_pinned_needs': top_pinned_needs,
        'today_iso': today.isoformat(),
        'month_start_iso': today.replace(day=1).isoformat(),
    }
