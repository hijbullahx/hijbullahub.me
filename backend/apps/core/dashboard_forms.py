from django import forms
from django.utils import timezone

from apps.about.models import About
from apps.achievements.models import Achievement
from apps.ai_lab.models import AILab
from apps.contact.models import ContactProfile, Feedback
from apps.core.models import (
    EmailTemplate,
    Highlight,
    HomeSection,
    InquiryType,
    NavItem,
    NewsItem,
    PageContent,
    SiteText,
)
from apps.core.validators import optimize_uploaded_image, validate_uploaded_document, validate_uploaded_image
from apps.education.models import Education
from apps.experience.models import Experience
from apps.hero.models import Hero
from apps.projects.models import Project, ProjectImage, Tag
from apps.research.models import Research
from apps.site_settings.models import SiteSetting
from apps.skills.models import Skill


class ValidatedImageField(forms.FileField):
    """Form field that enforces deep raster-image validation via validators.py."""

    def __init__(self, *args, field_label="Image", **kwargs):
        self.field_label = field_label
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        uploaded = super().clean(data, initial)
        if uploaded and uploaded is not initial:
            is_valid, err = validate_uploaded_image(uploaded, field_name=self.field_label)
            if not is_valid:
                raise forms.ValidationError(err)
            return optimize_uploaded_image(uploaded)
        return uploaded


class ValidatedDocumentField(forms.FileField):
    """Form field that enforces PDF / raster-image document validation via validators.py."""

    def __init__(self, *args, field_label="Document/Certificate", **kwargs):
        self.field_label = field_label
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        uploaded = super().clean(data, initial)
        if uploaded and uploaded is not initial:
            is_valid, err = validate_uploaded_document(uploaded, field_name=self.field_label)
            if not is_valid:
                raise forms.ValidationError(err)
        return uploaded


class HeroForm(forms.ModelForm):
    name = forms.CharField(max_length=120, required=False)
    tagline = forms.CharField(max_length=255, required=False)
    short_bio = forms.CharField(required=False)
    profile_image = ValidatedImageField(field_label="Profile image")

    class Meta:
        model = Hero
        fields = ["name", "tagline", "short_bio", "profile_image"]

    def clean_name(self):
        val = (self.cleaned_data.get("name") or "").strip()
        if not val and self.instance and self.instance.pk:
            return self.instance.name
        if not val:
            raise forms.ValidationError("Name is required.")
        return val

    def clean_tagline(self):
        val = (self.cleaned_data.get("tagline") or "").strip()
        if not val and "tagline" not in self.data and self.instance and self.instance.pk:
            return self.instance.tagline
        return val

    def clean_short_bio(self):
        val = (self.cleaned_data.get("short_bio") or "").strip()
        if not val and "short_bio" not in self.data and self.instance and self.instance.pk:
            return self.instance.short_bio
        return val


class AboutForm(forms.ModelForm):
    mission_statement = forms.CharField(required=False)
    vision_2030 = forms.CharField(required=False)
    long_bio = forms.CharField(required=False)
    quote = forms.CharField(max_length=255, required=False)
    image = ValidatedImageField(field_label="About image")

    class Meta:
        model = About
        fields = ["mission_statement", "vision_2030", "long_bio", "quote", "image"]


class SkillForm(forms.ModelForm):
    name = forms.CharField(max_length=100, required=True)
    category = forms.CharField(max_length=50, required=False)
    level = forms.IntegerField(min_value=0, max_value=100, required=False)
    icon = ValidatedImageField(field_label="Skill icon")

    class Meta:
        model = Skill
        fields = ["name", "category", "level", "icon"]

    def clean_name(self):
        val = (self.cleaned_data.get("name") or "").strip()
        if not val:
            raise forms.ValidationError("Skill name is required.")
        return val

    def clean_category(self):
        val = (self.cleaned_data.get("category") or "").strip()
        if val:
            return val
        if self.instance and self.instance.pk:
            return self.instance.category
        return "General"

    def clean_level(self):
        val = self.cleaned_data.get("level")
        if val is None:
            return self.instance.level if (self.instance and self.instance.pk) else 80
        return val


class ProjectForm(forms.ModelForm):
    status = forms.ChoiceField(choices=Project.STATUS_CHOICES, required=False)
    featured_image = ValidatedImageField(field_label="Project featured image")
    tech_stack = forms.CharField(required=False)

    class Meta:
        model = Project
        fields = [
            "title",
            "status",
            "role",
            "year",
            "outcome",
            "is_live",
            "short_description",
            "full_description",
            "problem_statement",
            "architecture_overview",
            "github_link",
            "live_link",
            "demo_video_url",
            "featured",
            "featured_image",
        ]

    def clean_status(self):
        val = (self.cleaned_data.get("status") or "").strip()
        if not val:
            return self.instance.status if (self.instance and self.instance.pk) else "ongoing"
        return val

    def clean(self):
        cleaned = super().clean()
        full_desc = (cleaned.get("full_description") or "").strip()
        short_desc = (cleaned.get("short_description") or "").strip()
        if not short_desc and full_desc:
            short_desc = full_desc[:250].rsplit(" ", 1)[0] if len(full_desc) > 250 else full_desc
            cleaned["short_description"] = short_desc
        return cleaned

    def save(self, commit=True):
        project = super().save(commit=commit)
        if commit and "tech_stack" in self.data:
            raw_tags = self.cleaned_data.get("tech_stack", "")
            tag_names = [t.strip() for t in raw_tags.split(",") if t.strip()]
            tag_objs = []
            for name in tag_names:
                tag_obj, _ = Tag.objects.get_or_create(name=name)
                tag_objs.append(tag_obj)
            project.tech_stack.set(tag_objs)
        return project


class EducationForm(forms.ModelForm):
    institution_type = forms.ChoiceField(choices=Education.INSTITUTION_TYPES, required=False)
    start_date = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    end_date = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    institution_logo = ValidatedImageField(field_label="Institution logo")
    certificate = ValidatedDocumentField(field_label="Certificate")

    class Meta:
        model = Education
        fields = [
            "degree_name",
            "institution_name",
            "location",
            "institution_type",
            "start_date",
            "end_date",
            "result",
            "thesis_title",
            "advisor",
            "description",
            "is_current",
            "institution_logo",
            "certificate",
        ]

    def clean_institution_type(self):
        val = (self.cleaned_data.get("institution_type") or "").strip()
        if not val:
            return self.instance.institution_type if (self.instance and self.instance.pk) else "university"
        return val

    def clean_start_date(self):
        val = self.cleaned_data.get("start_date")
        if val is None:
            if self.instance and self.instance.pk and self.instance.start_date:
                return self.instance.start_date
            return timezone.localdate()
        return val


class ExperienceForm(forms.ModelForm):
    start_date = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    end_date = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    logo = ValidatedImageField(field_label="Organization logo")

    class Meta:
        model = Experience
        fields = [
            "role",
            "organization",
            "location",
            "employment_type",
            "start_date",
            "end_date",
            "duration",
            "description",
            "highlight",
            "logo",
        ]


class AILabForm(forms.ModelForm):
    status = forms.ChoiceField(choices=AILab.STATUS_CHOICES, required=False)

    class Meta:
        model = AILab
        fields = [
            "title",
            "model_name",
            "dataset_name",
            "dataset_url",
            "link",
            "details",
            "accuracy",
            "precision",
            "recall",
            "f1_score",
            "status",
        ]

    def clean_status(self):
        val = (self.cleaned_data.get("status") or "").strip()
        if not val:
            return self.instance.status if (self.instance and self.instance.pk) else "active"
        return val


class ResearchForm(forms.ModelForm):
    status = forms.ChoiceField(choices=Research.STATUS_CHOICES, required=False)
    publication_type = forms.ChoiceField(
        choices=[("", "---------"), *Research.PUBLICATION_TYPE_CHOICES],
        required=False,
    )
    pdf_upload = ValidatedDocumentField(field_label="Research PDF")

    class Meta:
        model = Research
        fields = [
            "title",
            "contributors",
            "authors",
            "venue",
            "year",
            "doi",
            "publication_type",
            "status",
            "abstract",
            "paper_link",
            "pdf_upload",
        ]

    def clean_status(self):
        val = (self.cleaned_data.get("status") or "").strip()
        if not val:
            return self.instance.status if (self.instance and self.instance.pk) else "published"
        return val


class AchievementForm(forms.ModelForm):
    date = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    badge_image = ValidatedImageField(field_label="Achievement badge")
    certificate_file = ValidatedDocumentField(field_label="Certificate or recognition letter")

    class Meta:
        model = Achievement
        fields = ["title", "issuer", "date", "certificate_link", "certificate_file", "badge_image"]


class ContactProfileForm(forms.ModelForm):
    icon_type = forms.ChoiceField(choices=ContactProfile.ICON_CHOICES, required=False)
    display_order = forms.IntegerField(min_value=0, required=False)
    profile_image = ValidatedImageField(field_label="Channel background image")

    class Meta:
        model = ContactProfile
        fields = ["title", "icon_type", "link", "display_order", "is_active", "profile_image"]

    def clean_icon_type(self):
        val = (self.cleaned_data.get("icon_type") or "").strip()
        if not val:
            return self.instance.icon_type if (self.instance and self.instance.pk) else "custom"
        return val

    def clean_display_order(self):
        val = self.cleaned_data.get("display_order")
        if val is None:
            return self.instance.display_order if (self.instance and self.instance.pk) else 0
        return val


class SiteSettingForm(forms.ModelForm):
    og_image = ValidatedImageField(field_label="OG image")

    class Meta:
        model = SiteSetting
        fields = [
            "site_title",
            "job_title",
            "subtitle",
            "summary",
            "availability",
            "location",
            "research_interests",
            "email",
            "meta_description",
            "cv_file",
            "og_image",
            "github_username",
            "github_url",
            "linkedin_url",
            "scholar_url",
            "orcid_url",
        ]


class AppearanceForm(forms.ModelForm):
    logo_image = ValidatedImageField(field_label="Logo image")
    favicon_image = ValidatedImageField(field_label="Favicon image")
    og_image = ValidatedImageField(field_label="OG image")

    class Meta:
        model = SiteSetting
        fields = [
            "brand_text",
            "short_brand_text",
            "logo_image",
            "favicon_image",
            "og_image",
            "default_theme",
            "accent_preset",
            "accent_custom_hex",
            "header_cta_label",
            "header_cta_url",
            "footer_text",
            "privacy_note",
        ]


class EmailSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSetting
        fields = [
            "notify_admin_on_contact",
            "send_visitor_autoreply",
            "email_signature_title",
        ]


class PageContentForm(forms.ModelForm):
    og_image = ValidatedImageField(field_label="Page OG image")

    class Meta:
        model = PageContent
        fields = ["title", "meta_description", "heading", "intro", "og_image"]


class HomeSectionForm(forms.ModelForm):
    class Meta:
        model = HomeSection
        fields = ["eyebrow", "heading", "intro", "cta_label", "cta_url", "is_visible", "item_limit"]


class NavItemForm(forms.ModelForm):
    class Meta:
        model = NavItem
        fields = ["label", "url_name", "url", "is_visible"]


class HighlightForm(forms.ModelForm):
    class Meta:
        model = Highlight
        fields = ["label", "source", "manual_value", "is_visible"]


class InquiryTypeForm(forms.ModelForm):
    class Meta:
        model = InquiryType
        fields = ["label", "show_budget_fields", "is_active"]


class EmailTemplateForm(forms.ModelForm):
    class Meta:
        model = EmailTemplate
        fields = ["subject", "body_text", "is_enabled"]


class SiteTextForm(forms.ModelForm):
    class Meta:
        model = SiteText
        fields = ["value"]


class NewsItemForm(forms.ModelForm):
    date = forms.DateField(required=True, input_formats=["%Y-%m-%d"])

    class Meta:
        model = NewsItem
        fields = ["date", "text", "link_url", "link_label", "is_visible"]


class ProjectImageForm(forms.ModelForm):
    image = ValidatedImageField(field_label="Project screenshot", required=True)

    class Meta:
        model = ProjectImage
        fields = ["image", "caption"]


class FeedbackForm(forms.ModelForm):
    name = forms.CharField(max_length=120, required=True)
    comment = forms.CharField(max_length=3000, required=False, widget=forms.Textarea)
    document = ValidatedDocumentField(field_label="Appreciation or recognition letter")

    class Meta:
        model = Feedback
        fields = ["name", "profession", "email", "comment", "document", "admin_reply", "display_order", "is_visible"]

    def clean(self):
        cleaned = super().clean()
        comment = (cleaned.get("comment") or "").strip()
        cleaned["comment"] = comment
        has_new_doc = bool(cleaned.get("document"))
        has_existing_doc = bool(self.instance and self.instance.pk and self.instance.document)
        clearing_doc = self.data.get("clear_document") == "on"
        has_doc = has_new_doc or (has_existing_doc and not clearing_doc)
        if not comment and not has_doc:
            raise forms.ValidationError("Please provide either a quote/endorsement or upload a letter (PDF or image).")
        return cleaned
