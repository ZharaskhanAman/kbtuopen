from django.core.exceptions import ValidationError
from django.contrib.auth import  login, get_user_model, logout
from django.shortcuts import redirect, render
from kbtuopen import settings
import hmac
from zoneinfo import ZoneInfo
import hashlib
import time
from core.models import Team, ContestSettings
from core.forms import TeamForm, OrganizationForm, ParticipantForm
from django.db.models import Count
from django.core.exceptions import PermissionDenied

def logoutView(request):
    logout(request)
    return redirect('home')

def telegramLoginView(request):

    req_parameters = request.GET
    

    bot_token = settings.TELEGRAM_BOT_TOKEN

    data_check_string = ['{}={}'.format(k, v)
                             for k, v in req_parameters.items() if k != 'hash']
    
    data_check_string = '\n'.join(sorted(data_check_string))
    
    built_hash = hmac.new(hashlib.sha256(bot_token.encode()).digest(),
                        msg=data_check_string.encode(),
                        digestmod=hashlib.sha256).hexdigest()


    if built_hash != req_parameters.get('hash'):
        raise ValidationError("Invalid hash")

    current_timestamp = int(time.time())
    auth_timestamp = int(req_parameters.get('auth_date'))

    if current_timestamp - auth_timestamp > 86400:
        raise ValidationError('Auth date is outdated')
    
    user_id = req_parameters.get('id')

    User = get_user_model()

    try:
        user = User.objects.get(username=user_id)
    except User.DoesNotExist:
        user = User.objects.create(username=user_id)
        user.set_unusable_password()


    login(request, user)

    return redirect('team')





def homePageView(request):
    from core.archive_data import EVENT
    settings_obj = ContestSettings.load()
    context = {
        "user": request.user,
        "registration_open": settings_obj.is_registration_open,
        "contest": settings_obj,
        "event": EVENT,
        "eyebrow": _home_eyebrow(settings_obj),
        **_home_share_texts(settings_obj),
        "results": _latest_results(),
        "teams_registered": Team.objects.annotate(num_members=Count('members')).filter(num_members__gt=0).count(),
    }
    return render(request, "index.html", context)


def _home_eyebrow(settings_obj):
    """Line above the home title, e.g. '36th edition · Almaty, KBTU, November 22, 2026'."""
    from django.utils import timezone
    start = timezone.localtime(settings_obj.start_at, ZoneInfo("Asia/Almaty"))
    return f"{settings_obj.edition_number} edition · Almaty, KBTU, {start:%B} {start.day}, {start.year}"


def _home_share_texts(settings_obj):
    """Title and description for link previews, matching the home page mode."""
    title = f"KBTU Open {settings_obj.season}"
    if settings_obj.is_registration_open:
        return {
            "og_title": f"{title}: registration is open",
            "og_description": "ICPC-style programming contest at KBTU. Teams of up to three, onsite or online, free for everyone.",
        }
    return {"og_title": f"{title}: the biggest Open yet"}


def _latest_results():
    """Headline numbers and the official podium of the latest archived edition."""
    from core.archive_data import EDITIONS, RESULTS_2026, sponsors_for
    edition = next(e for e in EDITIONS if e['edition'] == RESULTS_2026['edition'])
    official = [t for t in edition['teams'] if not t['unofficial']]
    return {
        **RESULTS_2026,
        'played': len(edition['teams']),
        'official': len(official),
        'podium': _with_medals(official[:3]),
        'sponsors': sponsors_for(edition['edition']),
    }


def participant_view(request):
    if request.method == 'POST':
        form = ParticipantForm(request.POST)

        if form.is_valid() and request.user.team.members.count() <= 2:
            participant_form = form.save(commit = False)
            participant_form.team = request.user.team
            participant_form.save()

            return redirect('team')

    raise ValidationError("Invalid request")


def teams_view(request):
    return render(request, 'teams.html', {'teams': Team.objects.annotate(num_members=Count('members')).filter(num_members__gt=0).order_by("id")})
    
def organization_view(request): 
    if request.method == 'POST':
        form = OrganizationForm(request.POST)

        if form.is_valid():
            form.save()
        
        return redirect('team')

    elif request.method == 'GET':
        form = OrganizationForm()
    
    return render(request, 'organization.html', {'form': form})

def team_view(request):
    team = None
    form = None
    participant_form = None

    if request.method == 'POST':
        form = TeamForm(request.POST)

        if form.is_valid():
            team_form = form.save(commit = False)
            team_form.owner = request.user
            team_form.save()
        
        return redirect('team')

    elif request.method == 'GET':
       

        if request.user.is_authenticated:
            
            
            if hasattr(request.user, "team"):
                team = request.user.team
                if team.members.count() < 3:
                    participant_form = ParticipantForm()
            else:
                form = TeamForm()

    from django.conf import settings
    is_registration_open = ContestSettings.objects.get(id=1)
    return render(request, 'team.html', {'form': form, 'user': request.user, 'team': team, 'participant_form': participant_form, 'is_reg_open': is_registration_open, 'debug': settings.DEBUG})


def dev_login_view(request):
    from django.conf import settings
    if not settings.DEBUG:
        raise PermissionDenied("Only available in DEBUG mode.")

    if request.method == 'POST':
        user_id = request.POST.get('user_id', '').strip()
        if user_id:
            User = get_user_model()
            user, _ = User.objects.get_or_create(username=user_id)
            if not user.has_usable_password():
                pass
            else:
                user.set_unusable_password()
                user.save()
            login(request, user)
        return redirect('team')
    raise PermissionDenied()


def delete_member(request, member_id):
    if not request.user.is_authenticated:
        raise PermissionDenied()
    from core.models import Participant
    try:
        member = Participant.objects.get(id=member_id, team=request.user.team)
    except (Participant.DoesNotExist, AttributeError):
        raise PermissionDenied()
    if request.method == 'POST':
        member.delete()
    return redirect('team')


def delete_team(request):
    user = request.user
    if not user or not user.is_authenticated:
        raise PermissionDenied("User must be authenticated.")

    try:
        team = user.team
    except AttributeError:
        raise PermissionDenied("User has no team.")

    team.delete()
    return redirect('home')


def halloffame_view(request):
    from core.archive_data import EDITIONS
    editions = [
        {**edition, 'podium': [{**t, 'members': _spaced(t['members'])} for t in edition['teams'] if not t['unofficial']][:3]}
        for edition in EDITIONS
    ]
    return render(request, 'halloffame.html', {'editions': editions})


def archive_standings_view(request):
    from core.archive_data import EDITIONS, sponsors_for
    selected = request.GET.get('edition', EDITIONS[0]['edition'])
    edition_data = next((e for e in EDITIONS if e['edition'] == selected), EDITIONS[0])
    teams = _with_medals(edition_data['teams'])
    return render(request, 'archive_standings.html', {
        'editions': EDITIONS,
        'selected': {
            **edition_data,
            'teams': teams,
            'official_count': sum(1 for t in teams if not t['unofficial']),
            'sponsors': sponsors_for(edition_data['edition']),
            'sponsor_list': _sponsor_list(sponsors_for(edition_data['edition'])),
        },
    })


SPONSOR_LINKS = {
    'Nace.ai': {'url': 'https://nace.ai', 'logo': 'nace-logo-black.svg'},
    'DeepInfra': {'url': 'https://deepinfra.com', 'logo': 'deepinfra.svg', 'dark': True},
}


def _sponsor_list(sponsors):
    """Split the 'A, B, C' sponsors line into chips, adding link and logo when known."""
    names = [name.strip() for name in sponsors.split(',') if name.strip()]
    return [{'name': name, **SPONSOR_LINKS.get(name, {})} for name in names]


MEDALS = ('gold', 'silver', 'bronze')


def _spaced(members):
    """Standings store members as 'A,B,C'; show them as 'A, B, C'."""
    return ', '.join(part.strip() for part in members.split(',') if part.strip())


def _with_medals(teams):
    """Annotate teams with a medal: only the first three official teams get one."""
    result, awarded = [], 0
    for team in teams:
        medal = None
        if not team['unofficial'] and awarded < len(MEDALS):
            medal = MEDALS[awarded]
            awarded += 1
        result.append({**team, 'members': _spaced(team['members']), 'medal': medal})
    return result


def contest_view(request):
    return render(request, 'contest.html')


def icpc26_results_view(request):
    teams = [
        {"rank": 1,   "old_rank": 1,   "name": "Master ka4ka",          "members": "Perdebay, Syrgabayev, Torekeldi",          "solved": 7, "penalty": "07:58:44"},
        {"rank": 2,   "old_rank": 2,   "name": "One more line",          "members": "Aspandiyarov, Beloussov, Merezhko",        "solved": 7, "penalty": "12:32:55"},
        {"rank": 4,   "old_rank": 4,   "name": "Min Code – Max Glow",    "members": "Abdulla, Kairat, Kaisa",                   "solved": 7, "penalty": "16:12:26"},
        {"rank": 15,  "old_rank": 18,  "name": "Rezero",                 "members": "Ashirbekov, Sopygali, Tobzhanov",          "solved": 6, "penalty": "07:12:46"},
        {"rank": 22,  "old_rank": 25,  "name": "O(DA²)",                 "members": "Darmakhan, Sergazyuly, Telengutov",        "solved": 6, "penalty": "10:00:21"},
        {"rank": 25,  "old_rank": 29,  "name": "Plus ULTRA",             "members": "Assalbekuly, Nurgazin, Rustem",            "solved": 6, "penalty": "11:03:21"},
        {"rank": 26,  "old_rank": 30,  "name": "Dzat",                   "members": "Amankulov, Amankulov, Oralbayev",          "solved": 6, "penalty": "12:33:22"},
        {"rank": 29,  "old_rank": 33,  "name": "IOMCHYDTCRY",            "members": "Lee, Nurikhanov, Taubay",                  "solved": 6, "penalty": "13:45:09"},
        {"rank": 32,  "old_rank": 37,  "name": "trust me bro",           "members": "Omarov, Yergali, Yermek",                  "solved": 6, "penalty": "14:42:28"},
        {"rank": 43,  "old_rank": 49,  "name": "len' dumat'",            "members": "Bekmurzin, Olzhabay, Ulykbek",             "solved": 5, "penalty": "05:21:56"},
        {"rank": 51,  "old_rank": 57,  "name": "pobedimye",              "members": "Bakhramov, Issayev, Talgatuly",            "solved": 5, "penalty": "07:56:34"},
        {"rank": 66,  "old_rank": 74,  "name": "Shadrinskoe 7.1",        "members": "Garifolla, Nursultan, Shpanova",           "solved": 5, "penalty": "16:08:46"},
        {"rank": 75,  "old_rank": 85,  "name": "Cicadas",                "members": "Kengesbek, Magzhan, Nogaibek",             "solved": 4, "penalty": "03:25:55"},
        {"rank": 78,  "old_rank": 89,  "name": "amebas",                 "members": "Imangali, Kaibulla, Sagit",                "solved": 4, "penalty": "04:30:34"},
        {"rank": 83,  "old_rank": 94,  "name": "KBTU 1",                 "members": "Akberen, Amanbay, Manarbek",               "solved": 4, "penalty": "06:43:20"},
        {"rank": 89,  "old_rank": 100, "name": "iq: below zero",         "members": "Alan, Aubakirov, Orunbai",                 "solved": 4, "penalty": "08:25:45"},
        {"rank": 93,  "old_rank": 104, "name": "CarTop",                 "members": "Aliyev, Kalmurat, Karbuzov",               "solved": 4, "penalty": "09:43:20"},
        {"rank": 100, "old_rank": 112, "name": "SunQar",                 "members": "Akhmetov, Myktybek, Sokolovskiy",          "solved": 4, "penalty": "11:23:00"},
        {"rank": 116, "old_rank": 133, "name": "unemployment",           "members": "Alimkhan, Nurislam, Nurym",                "solved": 3, "penalty": "01:46:48"},
        {"rank": 117, "old_rank": 134, "name": "probably optimal",       "members": "Abdulaziz, Abishev, Murat",                "solved": 3, "penalty": "02:14:25"},
        {"rank": 120, "old_rank": 137, "name": "L3GENDS",                "members": "Azim, Berdibek, Erkintaev",                "solved": 3, "penalty": "02:31:47"},
        {"rank": 122, "old_rank": 139, "name": "sub 0",                  "members": "Danial, Makhmud, Nurkanat",                "solved": 3, "penalty": "02:56:59"},
        {"rank": 125, "old_rank": 142, "name": "Attention is all u need","members": "Kurmanalina, Kushekbayev, Shamsadinov",    "solved": 3, "penalty": "03:17:53"},
        {"rank": 128, "old_rank": 146, "name": "Arcade",                 "members": "Leonid, Temirov, Zuyev",                   "solved": 3, "penalty": "03:39:22"},
        {"rank": 135, "old_rank": 154, "name": "DreamTeam",              "members": "Ospan, Sarsenov, Satayev",                 "solved": 3, "penalty": "04:39:45"},
        {"rank": 137, "old_rank": 156, "name": "Doitter",                "members": "Abeuov, Sagyndyq, Taubay",                 "solved": 3, "penalty": "05:08:53"},
        {"rank": 144, "old_rank": 163, "name": "VibeCoders",             "members": "Khamzin, Mukhametkali, Zhylkybay",         "solved": 3, "penalty": "06:16:12"},
        {"rank": 145, "old_rank": 164, "name": "1stTab",                 "members": "Abdaly, Raiymbek, Serikbay",               "solved": 3, "penalty": "06:22:37"},
        {"rank": 148, "old_rank": 167, "name": "Stack Underflow",        "members": "Baisarinov, Baktygerey, Kenenbayev",       "solved": 3, "penalty": "06:52:05"},
        {"rank": 151, "old_rank": 171, "name": "The Nameless Three",     "members": "Karimov, Nursultan, Zhantore",             "solved": 3, "penalty": "08:01:48"},
        {"rank": 162, "old_rank": 185, "name": "BUIYRSA",                "members": "Adilkhan, Kosshy, Orynbassar",             "solved": 3, "penalty": "13:55:28"},
        {"rank": 167, "old_rank": 190, "name": "Claude Wars",            "members": "Duda, Miroslav, Shamrikov",                "solved": 2, "penalty": "00:51:31"},
        {"rank": 173, "old_rank": 196, "name": "Ghosts",                 "members": "Assan, Aushet, Kyrykbay",                  "solved": 2, "penalty": "01:20:32"},
        {"rank": 179, "old_rank": 202, "name": "For the Emperor",        "members": "Kamalbek, Markabaev, Timuruly",            "solved": 2, "penalty": "01:37:23"},
        {"rank": 183, "old_rank": 206, "name": "Perfect Square",         "members": "Moldabayev, Orynbassar, Sabyrov",          "solved": 2, "penalty": "01:47:31"},
        {"rank": 191, "old_rank": 214, "name": "O(∞)",                   "members": "Dengelov, Ilya, Ivan",                     "solved": 2, "penalty": "02:23:48"},
        {"rank": 200, "old_rank": 224, "name": "Mathochists",            "members": "Bakbergen, Dochshechkina, Uteulova",       "solved": 2, "penalty": "03:08:40"},
        {"rank": 210, "old_rank": 234, "name": "AIM",                    "members": "Azamatov, Kerimbay, Toktarov",             "solved": 2, "penalty": "03:48:34"},
        {"rank": 214, "old_rank": 238, "name": "Runtime Terror1",        "members": "Khanbekov, Korkmazov, Zakirov",            "solved": 2, "penalty": "04:04:20"},
        {"rank": 246, "old_rank": 271, "name": "O(logn)",                "members": "Gaibulla, Oralbek, Ortay",                 "solved": 2, "penalty": "09:05:33"},
        {"rank": 257, "old_rank": 282, "name": "Cookers",                "members": "amanbek, Malik, Perdekozhin",              "solved": 1, "penalty": "00:10:58"},
        {"rank": 261, "old_rank": 286, "name": "Infinite Loop",          "members": "Kabylbek, Rakhmatbek, Shatekova",          "solved": 1, "penalty": "00:13:53"},
        {"rank": 277, "old_rank": 303, "name": "0 chances to win",       "members": "Beldiyar, Nesipkhan, Sanzhar",             "solved": 1, "penalty": "01:22:02"},
        {"rank": 324, "old_rank": 302, "name": "C1",                     "members": "Kireikhankyzy, Sagdiyeva, Sarzhan",        "solved": 1, "penalty": "—"},
    ]
    return render(request, 'icpc26_results.html', {'teams': teams})
