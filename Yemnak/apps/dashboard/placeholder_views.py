
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required


# ==========================================
# PLACEHOLDER SECTIONS
# ==========================================

PLACEHOLDER_SECTIONS = {

    "provider_approvals": {

        "title": "طلبات الاعتماد",

        "eyebrow": "الإدارة",

        "icon": "bi-patch-check",

        "description": (
            "إدارة طلبات اعتماد مزودي الخدمات "
            "ومراجعة بياناتهم واتخاذ قرارات الاعتماد."
        ),

        "stage": "A04",

        "features": [

            "عرض طلبات الاعتماد الجديدة",

            "مراجعة بيانات مزود الخدمة",

            "قبول ورفض طلبات الاعتماد",

            "إعادة طلب التحقق من المزود",

            "تعليق وإعادة تنشيط المزودين",

            "سجل قرارات الاعتماد",

        ],

    },


    "bookings_list": {

        "title": "إدارة الحجوزات",

        "eyebrow": "إدارة المنصة",

        "icon": "bi-calendar-check",

        "description": (
            "متابعة حجوزات العملاء والخدمات "
            "ومراقبة حالات الطلبات في المنصة."
        ),

        "stage": "A07",

        "features": [

            "عرض جميع الحجوزات",

            "البحث والتصفية حسب حالة الحجز",

            "عرض تفاصيل الحجز",

            "متابعة العملاء ومزودي الخدمات",

            "معالجة حالات الإلغاء",

            "متابعة سجل عمليات الحجز",

        ],

    },


    "reviews_list": {

        "title": "إدارة التقييمات",

        "eyebrow": "إدارة المنصة",

        "icon": "bi-star",

        "description": (
            "متابعة تقييمات العملاء للخدمات "
            "ومراقبة جودة المحتوى المنشور."
        ),

        "stage": "A08",

        "features": [

            "عرض تقييمات العملاء",

            "البحث والتصفية حسب التقييم",

            "عرض بيانات الخدمة والمزود",

            "إخفاء التقييمات المخالفة",

            "استعادة التقييمات المخفية",

            "سجل إجراءات الرقابة الإدارية",

        ],

    },


    "reports": {

        "title": "التقارير والإحصائيات",

        "eyebrow": "النظام",

        "icon": "bi-bar-chart",

        "description": (
            "متابعة أداء المنصة وتحليل بيانات "
            "المستخدمين والخدمات والحجوزات."
        ),

        "stage": "A09",

        "features": [

            "إحصائيات المستخدمين",

            "إحصائيات مزودي الخدمات",

            "تحليل الخدمات والتصنيفات",

            "إحصائيات المناسبات والحجوزات",

            "مؤشرات الأداء العامة",

            "التقارير وتصدير البيانات",

        ],

    },


    "settings": {

        "title": "إعدادات المنصة",

        "eyebrow": "النظام",

        "icon": "bi-gear",

        "description": (
            "إدارة إعدادات المنصة والتكاملات "
            "والخصائص التشغيلية المتاحة."
        ),

        "stage": "A10 - A13",

        "features": [

            "الإعدادات العامة للمنصة",

            "إعدادات الإشعارات",

            "إعدادات الأمان والصلاحيات",

            "إعدادات الخرائط والمواقع",

            "إعدادات الذكاء الاصطناعي",

            "إعدادات تكامل WhatsApp",

        ],

    },

}


# ==========================================
# SHARED PLACEHOLDER RENDERER
# ==========================================

def render_placeholder(request, section_key):

    section = PLACEHOLDER_SECTIONS[section_key]

    context = {

        "section": section,

        "breadcrumb": section["title"],

    }

    return render(
        request,
        "dashboard/placeholder.html",
        context,
    )


# ==========================================
# PROVIDER APPROVALS
# ==========================================

@admin_required
@require_safe
def provider_approvals(request):

    return render_placeholder(
        request,
        "provider_approvals",
    )


# ==========================================
# BOOKINGS
# ==========================================

@admin_required
@require_safe
def bookings_list(request):

    return render_placeholder(
        request,
        "bookings_list",
    )


# ==========================================
# REVIEWS
# ==========================================

@admin_required
@require_safe
def reviews_list(request):

    return render_placeholder(
        request,
        "reviews_list",
    )


# ==========================================
# REPORTS
# ==========================================

@admin_required
@require_safe
def reports(request):

    return render_placeholder(
        request,
        "reports",
    )


# ==========================================
# SETTINGS
# ==========================================

@admin_required
@require_safe
def settings(request):

    return render_placeholder(
        request,
        "settings",
    )
