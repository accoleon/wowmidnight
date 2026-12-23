-- Add achievement reward for Archaeology related achievements

DELETE FROM `achievement_reward` WHERE `ID`=4854;
INSERT INTO `achievement_reward` (`ID`, `TitleA`, `TitleH`, `Subject`, `Body`) VALUES
(4854, 189, 189, '', '');
UPDATE `achievement_reward` SET `TitleA`=190, `TitleH`=190, `Subject`='', `Body`='' WHERE `ID`=4855;
UPDATE `achievement_reward` SET `TitleA`=191, `TitleH`=191, `Subject`='', `Body`='' WHERE `ID`=4856;
