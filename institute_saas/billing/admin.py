from django.contrib import admin
from billing.models import (
    InstituteModuleConfig,
    InstituteSubscription,
    ModuleCatalog,
    SubscriptionInvoice,
    SubscriptionPlan,
)

admin.site.register(ModuleCatalog)
admin.site.register(SubscriptionPlan)
admin.site.register(InstituteSubscription)
admin.site.register(InstituteModuleConfig)
admin.site.register(SubscriptionInvoice)
