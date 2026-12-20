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
