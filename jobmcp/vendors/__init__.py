"""Vendor registry. To add an ATS: write a Vendor subclass and list it here."""

from __future__ import annotations

from .applytojob import ApplyToJob
from .ashby import Ashby
from .bamboohr import BambooHR
from .agilehr import AgileHR
from .careerplug import CareerPlug
from .comeet import Comeet
from .freshteam import Freshteam
from .hibob import HiBob
from .homerun import Homerun
from .join import Join
from .recruiterflow import Recruiterflow
from .softgarden import Softgarden
from .careerpuck import CareerPuck
from .crelate import Crelate
from .fountain import Fountain
from .getro import Getro
from .manatal import Manatal
from .zoho import Zoho
from .applicantpro import ApplicantPro, ISolved
from .dover import Dover
from .jibeapply import JibeApply
from .recruitcrm import RecruitCRM
from .base import Vendor
from .pageup import PageUp
from .peopleadmin import PeopleAdmin
from .loxo import Loxo
from .simplicant import Simplicant
from .eightfold import Eightfold
from .oracle import Oracle
from .trakstar import Trakstar
from .prismhr import PrismHR
from .talentlyft import TalentLyft
from .occupop import Occupop
from .ycombinator import YCombinator
from .ukg import UKG, UltiPro
from .breezy import Breezy
from .gem import Gem
from .google import Google
from .meta import Meta
from .netflix import Netflix
from .greenhouse import Greenhouse
from .icims import ICIMS
from .jobvite import Jobvite
from .lever import Lever
from .paylocity import Paylocity
from .personio import Personio
from .pinpoint import Pinpoint
from .recruitee import Recruitee
from .rippling import Rippling
from .smartrecruiters import SmartRecruiters
from .teamtailor import Teamtailor
from .workable import Workable
from .workday import Workday
from .appone import AppOne
from .applicantstack import ApplicantStack
from .avature import Avature
from .beesite import BeeSite
from .clearcompany import ClearCompany
from .collage import Collage
from .flatchr import Flatchr
from .emply import Emply
from .dvinci import DVinci
from .deel import Deel
from .easycruit import EasyCruit
from .factorial import Factorial
from .applitrack import AppliTrack
from .higherme import HigherMe
from .hirehive import HireHive
from .hireclick import HireClick
from .hiringthing import HiringThing
from .hiringroom import HiringRoom
from .inhire import InHire
from .inrecruiting import InRecruiting
from .uhigher import Uhigher
from .polymer import Polymer
from .prevueaps import PrevueAPS
from .prospective import Prospective
from .reachmee import ReachMee
from .recman import Recman
from .redrover import RedRover
from .schoolspring import SchoolSpring
from .traffit import Traffit
from .talentsoft import Talentsoft
from .taleo import Taleo
from .taleotbe import TaleoBE
from .talentech import Talentech
from .taleez import Taleez
from .umantis import Umantis
from .varbi import Varbi
from .velorahr import VeloraHR
from .werecruit import WeRecruit
from .cvwarehouse import CVWarehouse
from .hrlab import HRlab
from .hrmanager import HRManager
from .jobylon import Jobylon
from .keka import Keka
from .kula import Kula
from .lucca import Lucca
from .neogov import Neogov
from .odoo import Odoo
from .onlyfy import Onlyfy
from .amazon import Amazon
from .apple import Apple
from .atlassian import Atlassian
from .goldmansachs import GoldmanSachs
from .ibm import IBM
from .epam import Epam
from .dassault import Dassault
from .meituan import Meituan
from .tencent import Tencent
from .tiktok import TikTok
from .garena import Garena
from .bolt import Bolt
from .aldi_nord import AldiNord
from .bwi import Bwi
from .deutschebahn import DeutscheBahn
from .heckler_koch import HecklerKoch
from .rheinmetall import Rheinmetall
from .tkms import Tkms

VENDORS: dict[str, Vendor] = {
    v.name: v
    for v in (
        Greenhouse(),
        Lever(),
        Ashby(),
        Workable(),
        SmartRecruiters(),
        Recruitee(),
        BambooHR(),
        Personio(),
        Teamtailor(),
        Breezy(),
        Workday(),
        ICIMS(),
        Paylocity(),
        Gem(),
        Google(),
        Meta(),
        Netflix(),
        Jobvite(),
        Pinpoint(),
        Rippling(),
        ApplyToJob(),
        AgileHR(),
        CareerPlug(),
        Comeet(),
        Freshteam(),
        HiBob(),
        Homerun(),
        Join(),
        Recruiterflow(),
        Softgarden(),
        CareerPuck(),
        Crelate(),
        Fountain(),
        Getro(),
        Manatal(),
        Zoho(),
        ApplicantPro(),
        ISolved(),
        PrismHR(),
        Trakstar(),
        Oracle(),
        Eightfold(),
        Loxo(),
        Simplicant(),
        PageUp(),
        PeopleAdmin(),
        UltiPro(),
        UKG(),
        YCombinator(),
        Occupop(),
        TalentLyft(),
        Dover(),
        JibeApply(),
        RecruitCRM(),
        AppOne(),
        ApplicantStack(),
        Avature(),
        BeeSite(),
        ClearCompany(),
        Collage(),
        Flatchr(),
        Emply(),
        DVinci(),
        Deel(),
        EasyCruit(),
        Factorial(),
        AppliTrack(),
        HigherMe(),
        HireHive(),
        HireClick(),
        HiringThing(),
        HiringRoom(),
        InHire(),
        InRecruiting(),
        Uhigher(),
        Polymer(),
        PrevueAPS(),
        Prospective(),
        ReachMee(),
        Recman(),
        RedRover(),
        SchoolSpring(),
        Traffit(),
        Talentsoft(),
        Taleo(),
        TaleoBE(),
        Talentech(),
        Taleez(),
        Umantis(),
        Varbi(),
        VeloraHR(),
        WeRecruit(),
        CVWarehouse(),
        HRlab(),
        HRManager(),
        Jobylon(),
        Keka(),
        Kula(),
        Lucca(),
        Neogov(),
        Odoo(),
        Onlyfy(),
        Amazon(),
        Apple(),
        Atlassian(),
        GoldmanSachs(),
        IBM(),
        Epam(),
        Dassault(),
        Meituan(),
        Tencent(),
        TikTok(),
        Garena(),
        Bolt(),
        AldiNord(),
        Bwi(),
        DeutscheBahn(),
        HecklerKoch(),
        Rheinmetall(),
        Tkms(),
    )
}


def classify(url: str) -> tuple[str, str] | None:
    """(vendor, board) for any URL, or None."""
    for v in VENDORS.values():
        board = v.board_from_url(url)
        if board:
            return v.name, board
    return None
