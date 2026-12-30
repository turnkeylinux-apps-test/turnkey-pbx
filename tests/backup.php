<?php
// Steps of backup.sh: make (extension 4199 and backup job), del, show
$bootstrap_settings['freepbx_auth'] = false; require '/etc/freepbx.conf'; $p = FreePBX::Create();
$ext='4199';
switch ($argv[1]) {
case 'make':
  $r=$p->Core->processQuickCreate('pjsip',$ext,['name'=>'Backup test','secret'=>'s3cretbackup4199','outboundcid'=>'','vm'=>'yes','vmpwd'=>'7391','email'=>'','um'=>'no','um-groups'=>[]]); echo json_encode($r),"\n";
  $l=$p->Filestore->addItem('Local',['name'=>'test','desc'=>'test','path'=>'/var/spool/asterisk/backup','enabled'=>'yes']); echo "location $l\n";
  $id=$p->Backup->generateID(); $mods=array_map(fn($f)=>['modulename'=>basename(dirname($f)),'selected'=>true,'settings'=>[]],glob('/var/www/html/admin/modules/*/Backup.php'));
  echo count($mods)," modules\n";
  $p->Backup->updateGQLBackup(['id'=>$id,'backup_name'=>'test','backup_description'=>'test','backup_items'=>$mods,'backup_storage'=>["Local_$l"],'backup_schedule'=>'','schedule_enabled'=>'no','maintage'=>'','maintruns'=>'','backup_email'=>'','warmspareenabled'=>'no']);
  file_put_contents('/run/turnkey-pbx-test-id',$id); break;
case 'del': $p->Core->delUser($ext); $p->Core->delDevice($ext);
case 'show': $d=$p->Core->getDevice($ext); echo "extension: ",$d['description']??'none',' secret ',$d['secret']??'-',"\n";
}
