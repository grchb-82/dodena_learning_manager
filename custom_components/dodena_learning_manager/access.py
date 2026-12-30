"""Server-side child binding shared by the sidebar and learner journal actions."""
from .providers.companion import response_user


def learner_profiles(manager,user_id):
    if not user_id:
        return []
    found = []
    for profile in manager.config['children']:
        explicit = profile.get('panel_user')
        if explicit:
            if explicit == user_id:
                found.append(profile)
            continue
        route = manager.feedback.route(profile)
        if route and route.user and response_user(profile,route) == route.user == user_id:
            found.append(profile)
    return found if len(found)==1 else []


def child_user_ids(manager):
    """Include explicit bindings and any verified learner account (even ambiguous)."""
    users=set()
    for profile in manager.config['children']:
        for key in ('panel_user','feedback_user'):
            if profile.get(key):
                users.add(profile[key])
        route=manager.feedback.route(profile)
        if route and route.user:
            users.add(route.user)
    return users


def guardian(manager,user):
    if not user or not getattr(user,'is_active',False):
        return False
    if getattr(user,'is_admin',False):
        return False
    ident=getattr(user,'id',None)
    assigned=manager.config.get('guardian_users',[])
    return bool(not getattr(user,'system_generated',False) and ident and isinstance(assigned,list) and ident in assigned
                and ident not in child_user_ids(manager))


def can_manage(manager,user):
    return bool(user and getattr(user,'is_active',False)
                and (getattr(user,'is_admin',False) or guardian(manager,user)))
