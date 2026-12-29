from django.contrib import admin

from apps.core.models import (
    EmailTemplate,
    Highlight,
    HomeSection,
    InquiryType,
    NavItem,
    PageContent,
    SiteText,
)

admin.site.site_header = "Md. Taher Bin Omar Hijbullah — CMS"
admin.site.site_title = "Portfolio Admin"
admin.site.index_title = "Portfolio Content Management"


@admin.register(SiteText)
class SiteTextAdmin(admin.ModelAdmin):
    list_display = ("key", "value", "updated_at")
    search_fields = ("key", "value", "description")


@admin.register(PageContent)
class PageContentAdmin(admin.ModelAdmin):
    list_display = ("key", "title", "heading", "updated_at")


@admin.register(HomeSection)
class HomeSectionAdmin(admin.ModelAdmin):
    list_display = ("key", "heading", "is_visible", "display_order", "item_limit")
    list_editable = ("is_visible", "display_order", "item_limit")


@admin.register(NavItem)
class NavItemAdmin(admin.ModelAdmin):
    list_display = ("key", "label", "url_name", "url", "display_order", "is_visible")
    list_editable = ("label", "display_order", "is_visible")


@admin.register(Highlight)
class HighlightAdmin(admin.ModelAdmin):
    list_display = ("label", "source", "manual_value", "display_order", "is_visible")
    list_editable = ("display_order", "is_visible")


@admin.register(InquiryType)
class InquiryTypeAdmin(admin.ModelAdmin):
    list_display = ("key", "label", "show_budget_fields", "display_order", "is_active")
    list_editable = ("label", "show_budget_fields", "display_order", "is_active")


@admin.register(EmailTemplate)
class EmailTemplateAdmin(admin.ModelAdmin):
    list_display = ("key", "subject", "is_enabled", "updated_at")
    list_editable = ("is_enabled",)
