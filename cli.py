from __future__ import unicode_literals

import os
import sys
import textwrap
from typing import Dict, List

# Embedded python doesn't have current directory as path
if os.getcwd() not in sys.path:
    print("Startup: Adding {} to path".format(os.getcwd()))
    sys.path.append(os.getcwd())

import argparse
import main as gui_main
import common
import uminekoInstaller
import uminekoNScripterInstaller
import higurashiInstaller
import logger
import installConfiguration
import sys
import re

higu_chapter_regex = re.compile(r'Ch\.\d')

_RE_COMBINE_WHITESPACE = re.compile(r"\s+")

# Only allow letters, numbers, spaces, hyphen
badchars = re.compile(r"[^a-zA-Z0-9 -]")

def GetSimpleID(original_id: str):
    temp = original_id

    # Workaround to strip the (Ch. 5-8) part of Umineko Answer (Ch. 5-8) etc.
    temp = temp.replace('(Ch. 1-4)', '').replace('(Ch. 5-8)', '')

    # Workaround to strip the Ch.5 from Meakashi Ch.5 etc.
    temp = higu_chapter_regex.sub('', temp)

    # Workaround for some names with special characters
    temp = badchars.sub('', temp)

    # Combine any whitespace
    temp = _RE_COMBINE_WHITESPACE.sub(" ", temp)

    temp = temp.lower().replace(' ', '-').replace(':', '').strip('-').strip()

    return temp

class ModGroupChoice:
    def __init__(self, name, is_radio) -> None:
        self.name = name #type: str
        self.is_radio = is_radio #type: bool
        self.options = [] # type: List[installConfiguration.ModOption]

    def AddOption(self, option: installConfiguration.ModOption):
        self.options.append(option)

    def Print(self, as_default: bool, indent_level: int, enabled_only=False):
        defaultString = "Default" if as_default else "Enabled"
        choose_string = "choose ONE" if self.is_radio else "choose ANY"
        print(textwrap.indent(f"{self.name} {choose_string}:", indent_level * '    '))
        for opt in self.options:
            simple_id = GetSimpleID(opt.id)
            if not enabled_only or (enabled_only and opt.value):
                print(textwrap.indent(f"    MOD_OPTION: [{simple_id}] {defaultString}: [{opt.value}]", indent_level * '    '))

    def EnableOption(self, simple_id: str):
        if self.is_radio:
            # If this is "select one" type option, then turn off options except selected one
            for opt in self.options:
                if GetSimpleID(opt.id) == simple_id:
                    opt.value = True
                else:
                    opt.value = False
        else:
            # If select any, just turn on the selected one, ignoring others
            for opt in self.options:
                if GetSimpleID(opt.id) == simple_id:
                    opt.value = True
                    break

    def AnyOptionEnabled(self) -> bool:
        return any(opt.value for opt in self.options)

class SubModOptionIndex:
    def __init__(self, sub_mod_config: installConfiguration.SubModConfig) -> None:
        self.sub_mod_config = sub_mod_config

        # Collect options belonging to the same group, as well as whether
        # group is a radio or checkbox type option
        groupsDict = {} #type: Dict[str, ModGroupChoice]
        for opt in sub_mod_config.modOptions:
            if opt.group not in groupsDict:
                groupsDict[opt.group] = ModGroupChoice(opt.group, opt.isRadio)
            groupsDict[opt.group].AddOption(opt)
        self.modGroupChoices = list(groupsDict.values())

        # Build mapping of option id -> which group the option is in
        self.simple_id_to_group = {} #type: Dict[str, ModGroupChoice]
        for group in self.modGroupChoices:
            for opt in group.options:
                simple_id = GetSimpleID(opt.id)
                self.simple_id_to_group[simple_id] = group

    def EnableOptions(self, user_chosen_option_ids: List[str]):
        for user_option_id in user_chosen_option_ids:
            # Get the group associated with the passed in id, then set the option
            simple_id = GetSimpleID(user_option_id)

            if simple_id not in self.simple_id_to_group:
                print(f"Error: Unknown option [{simple_id}] - run `cli.py list` to list all valid options.")
                exit(-1)

            group = self.simple_id_to_group[simple_id]
            group.EnableOption(simple_id)

    def GetModGroupChoices(self) -> List[ModGroupChoice]:
        return self.modGroupChoices

def main(*, game_name, game_path, mod_type, command, mod_options=[], is_steam=True):
    sys.stdout = logger.Logger(common.Globals.LOG_FILE_PATH)
    logger.setGlobalLogger(sys.stdout)
    sys.stderr = logger.StdErrRedirector(sys.stdout)
    common.Globals.scanForExecutables()
    modList = gui_main.getModList()
    subModList = gui_main.getSubModConfigList(modList) # type: List[installConfiguration.SubModConfig]

    # Find the submod corresponding to the user's choce of game and mod type
    # Note that internally the installer:
    #  - Calls "game_name" as SubModConfig.modName
    #  - Calls "mod_type" as SubModConfig.subModName
    neededSubMod = None
    target_mod_type = GetSimpleID(mod_type)
    target_game_name = GetSimpleID(game_name)
    for submod in subModList:
        if GetSimpleID(submod.modName) == target_game_name:
           if GetSimpleID(submod.subModName) == target_mod_type:
               neededSubMod = submod
               break

    if neededSubMod is None:
        print("Couldn't find mod type/game name combination. Valid combinations are:")
        for submod in subModList:
            simple_game_name = GetSimpleID(submod.modName)
            simple_mod_type = GetSimpleID(submod.subModName)
            print(f"Game Name: [{simple_game_name}] Mod Type: [{simple_mod_type}]")
            return
    else:
        print(f"Selected Game: [{GetSimpleID(neededSubMod.modName)}] | Type: [{GetSimpleID(neededSubMod.subModName)}]")

        subModOptionIndex = SubModOptionIndex(neededSubMod)
        subModOptionIndex.EnableOptions(mod_options)

        print("The following options were selected:")
        for group in subModOptionIndex.GetModGroupChoices():
            if group.AnyOptionEnabled():
                group.Print(as_default=False, indent_level=0, enabled_only=True)

        install_config = installConfiguration.FullInstallConfiguration(
            neededSubMod, game_path, is_steam
        )
        if neededSubMod.family == "umineko":
            uminekoInstaller.mainUmineko(install_config)
        elif neededSubMod.family == "umineko_nscripter":
            uminekoNScripterInstaller.main(install_config)
        elif neededSubMod.family == "higurashi":
            higurashiInstaller.main(install_config)
        else:
            print(
                f"Submod family is not recognised, the script may be out of date."
                "Please ask us to update it."
            )

if __name__ == "__main__":
    argparser = argparse.ArgumentParser()
    subparsers = argparser.add_subparsers(dest='command')
    list_parser = subparsers.add_parser(
        'list',
        help='List all game names, mod types, and mod options, then exit without installing anything.')

    install_parser = subparsers.add_parser('install', help='Install a mod')

    install_parser.add_argument(
        "-g",
        "--game",
        dest="game_name",
        required=True,
        help='Name of the game, e.g. "minagoroshi" or "umineko-question"',
    )
    install_parser.add_argument(
        "-p",
        "--path",
        dest="game_path",
        required=True,
        help="Path to the game's install location",
    )
    install_parser.add_argument(
        "-m",
        "--mod-type",
        dest="mod_type",
        required=True,
        help=(
            'Submod type, can be "full" or "voice-only".'
            "For Umineko Answer Arcs, this should be "
            '"novel-mode", "adv-mode" or "voice-only".'
        ),
    )
    install_parser.add_argument(
        "-o",
        "--mod-option",
        action="append",
        dest="mod_options",
        metavar="MOD_OPTION",
        default=[],
        help=(
            'Enable a specific mod option, e.g. "bgm-fix". '
            "Can be repeated multiple times to enable many options."
        ),
    )
    install_parser.add_argument(
        "--non-steam",
        action="store_false",
        dest="is_steam",
        default=True,
        help="Specify if you're modding a non-Steam version of the game.",
    )

    args = argparser.parse_args()

    if args.command == 'list':
        modList = gui_main.getModList()
        subModList = gui_main.getSubModConfigList(modList) #type: List[installConfiguration.SubModConfig]
        for submod in subModList:
            simple_game_name = GetSimpleID(submod.modName)
            simple_mod_type = GetSimpleID(submod.subModName)
            print(f"GAME_NAME: [{simple_game_name}] MOD_TYPE: [{simple_mod_type}]")
            subModOptionIndex = SubModOptionIndex(submod)
            for group in subModOptionIndex.GetModGroupChoices():
                group.Print(as_default=True, indent_level=1)

    else:
        main(**vars(args))
