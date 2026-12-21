from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def portal_page_url(context, number, key="page", anchor=""):
    request = context.get("request")
    from django.http import QueryDict
    params = request.GET.copy() if request is not None else QueryDict(mutable=True)
    key = key or "page"
    params.pop(key, None)
    params[key] = str(number)
    return "?" + params.urlencode() + ("#" + anchor if anchor else "")


@register.simple_tag
def portal_page_numbers(page):
    return page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
