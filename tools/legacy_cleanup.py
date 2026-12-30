"""Legacy free-reward handler overrides (no unearned currency).

features.py and features_war.py still contain mock endpoints that granted
currency/items on every call (or for arbitrary client keys). Those systems are
not modeled yet, so the handlers below are overridden to return 3503
(err_condition_not_enough_level) and never modify state:

features.py:
  * hero story / trial / turntable / growth battle-pass rewards
    (was +100 diamonds 101 + 5x item 500000 per call, unlimited)
  * world boss quest reward (+1 item 500000 per call, unlimited)
  * polar expedition rewards (+50 diamonds + 1 item per call, unlimited)
  * achievement reward (+50 diamonds + 1 item per call, unlimited)
  * build daily / build special / resource gift (free daily resources with no
    real build-milestone or pass progression)
  * shop_quick_buy (arbitrary item for free), limit-time shop / gift / exchange
    (+500000 per call), climbtower challenge (+500000 per call), endless trial
    claim (500000x2 per call), shelter wish daily 102/103 x10000 without real
    progression

features_war.py (was +gems 101 / item 500000 / other items on every call with
no real event progress, cost or claim ledger):
  * SvS cross-capital: help_revive, emblem/extra emblem, arms/fight
    personal+alliance goal rewards, most_lords rewards
  * Castle Battle (base_war) task/base rewards (capital war president reward is
    now a real config-backed handler in tools/capital_war.py, not blocked here)
  * SvS cross-capital buy_medkit (free medkits), magic potion process/task rewards
  * monster siege score/all/expert rewards, activity gift popup claim
  * fishing: end level, handbook/daily/task/BP rewards, free gift, double card,
    turntable
  * matching pairs box/task/consume/card/summary/free rewards; pachinko
    progress/task; slot matrix times/jackpot/task; three tiles quest/progress/
    over-level; dig treasure brick/quest; magic potion submit; pitch pot
    settle/task reward; trial game pass level
"""
from __future__ import annotations

import features

DENY = 3503

_FREE_REWARD_PROTOS = (
    # hero story / trial / turntable / growth battle pass
    "req_hero_story_claim_reward", "req_hero_trial_get_reward",
    "req_hero_turntable_play", "req_hero_turntable_extra_reward",
    "req_hero_turntable_get_free_gift", "req_hero_turntable_switch_version",
    "req_hero_growth_bp_get_free_gift_reward", "req_hero_growth_bp_get_all_reward",
    # world boss quest / polar expedition / achievements
    "req_world_boss_get_quest_reward",
    "req_polar_expedition_get_chest", "req_polar_expedition_get_all_chest",
    "req_polar_expedition_get_times_reward", "req_polar_expedition_merge_chest",
    "req_polar_expedition_get_daily_reward",
    "req_achievement_get_reward",
    # build milestone / resource gifts
    "req_get_build_daily_reward", "req_get_build_special_reward",
    "req_trigger_resource_gift",
    # shop / limit-time shop / exchange / climbtower / endless trial / shelter
    # wish free item & resource mocks (features.py: h_shop_quick_buy arbitrary
    # item for free, h_shop_extra +500000 per call, h_climbtower_challenge
    # +500000 per call, h_endless_trial_claim 500000x2 per call, h_shelter_wish
    # 102/103 x10000 per day without real progression)
    "req_shop_quick_buy",
    "req_limit_time_shop_buy", "req_limit_time_shop_get_free_gift",
    "req_limit_time_shop_get_box_reward", "req_limit_time_task_get_reward",
    "req_gift_buy_free_gift", "req_exchange_cdkey",
    "req_exchange_activity_exchange", "req_exchange_activity_exchange_all",
    "req_climbtower_challenge", "req_climbtower_quick_challenge",
    "req_boss_endless_trial_claim_achievement", "req_boss_endless_trial_claim_attack",
    "req_shelter_wish_get_wish_reward", "req_shelter_wish_get_harvest_reward",
    "req_shelter_wish_harvest_crop",
)


def _make(proto_name: str):
    def _deny(srv, conn, req):
        # state is never touched; request_log already records the attempt
        return features.ok(code=DENY)
    _deny.__name__ = "h_block_" + proto_name.replace("req_", "")
    return _deny


_WAR_FREE_REWARD_PROTOS = (
    # monster siege / activity gift popup
    "req_monster_siege_get_score_reward", "req_monster_siege_get_all_score_reward",
    "req_monster_siege_get_expert_reward", "req_activity_gift_popup_claim",
    # base war / capital war president reward
    "req_base_war_get_task_reward", "req_base_war_get_base_reward",
    # SvS cross-capital (free revive help gems + goal/emblem/most_lords rewards)
    "req_cross_capital_war_help_revive", "req_cross_capital_war_buy_medkit",
    "req_cross_capital_get_emblem_reward",
    "req_cross_capital_get_arms_personal_goal_reward",
    "req_cross_capital_get_arms_alliance_goal_reward",
    "req_cross_capital_get_fight_personal_goal_reward",
    "req_cross_capital_get_fight_alliance_goal_reward",
    "req_cross_capital_get_extra_emblem_reward",
    "req_cross_most_lords_get_reward", "req_cross_most_lords_get_special_reward",
    # fishing event
    "req_fishing_end_level", "req_fishing_take_handbook_reward",
    "req_fishing_get_free_gift", "req_fishing_use_double_card",
    "req_fishing_get_daily_rewards", "req_fishing_get_task_reward",
    "req_fishing_get_all_task_reward", "req_fishing_bp_get_reward",
    "req_fishing_bp_get_all_reward", "req_fishing_bp_get_extra_reward",
    "req_fishing_turntable_play",
    # mini-game events: matching pairs / pachinko / slot matrix / three tiles /
    # dig treasure / magic potion / pitch pot / trial game pass
    "req_matching_pairs_box_claim", "req_matching_pairs_task_claim",
    "req_matching_pairs_consume_claim", "req_matching_pairs_card_claim",
    "req_matching_pairs_summary", "req_matching_pairs_free_reward",
    "req_most_lords_get_reward",
    "req_pachinko_progress_reward", "req_pachinko_task",
    "req_slot_matrix_gain_times_reward", "req_slot_matrix_gain_jackpot",
    "req_slot_matrix_task_reward",
    "req_three_tiles_get_quest_reward", "req_three_tiles_get_progress_reward",
    "req_three_tiles_over_level",
    "req_dig_treasure_click_brick", "req_dig_treasure_gain_quest_reward",
    "req_magic_potion_submit", "req_magic_potion_process_reward",
    "req_magic_potion_task_reward",
    "req_pitch_pot_settle", "req_pitch_pot_task_reward",
    "req_trial_game_pass_level",
)

for _p in _FREE_REWARD_PROTOS + _WAR_FREE_REWARD_PROTOS:
    features.handler(_p)(_make(_p))
