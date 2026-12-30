"""Per-child optional phase6, Family Link and panel-access configuration."""
import json
import re
import voluptuous as vol
from homeassistant.helpers import selector
from .providers.phase6 import choices, collection_key, valid_id
from .providers.screen_time import DAYS, configured_screen, confirmed_minutes
from .fulfillment import options


def _choice(options):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options,mode=selector.SelectSelectorMode.DROPDOWN))


def _optional(key, value):
    return vol.Optional(key,default=value)


class ExternalOptionsMixin:
    def _select_external_child(self, user_input):
        if user_input is None:
            return False
        matches = [p for p in self._data['children'] if p['id'] == user_input.get('child_id')]
        if len(matches) != 1:
            return False
        self._external_child = matches[0]
        return True

    def _finish_external(self):
        return self.async_create_entry(title='',data=self._data)

    async def async_step_phase6(self,user_input=None):
        if not self._data['children']:
            return self.async_abort(reason='no_children')
        if self._select_external_child(user_input):
            return await self.async_step_phase6_profile()
        return self.async_show_form(step_id='phase6',data_schema=self._child_choice())

    async def async_step_phase6_profile(self,user_input=None):
        profile = self._external_child
        current = profile.get('phase6',{})
        available = {json.dumps([entry_id,row['learner_id']]):row for entry_id,row in await choices(self.hass)
                     if not any(other['id'] != profile['id'] and other.get('phase6',{}).get('learner_id') == row['learner_id']
                                for other in self._data['children'])}
        old = json.dumps([current['entry_id'],current['learner_id']]) if current else ''
        options = [{'value':'','label':'—'}] + [{'value':key,'label':row['name']} for key,row in available.items()]
        if old and old not in available:
            options.append({'value':old,'label':profile['name']+' (phase6 unavailable)'})
        errors = {}
        if user_input is not None:
            selected = user_input.get('source','')
            if not selected:
                profile.pop('phase6',None)
                if options(profile)['mode']!='combined':
                    profile.pop('screen_time',None)
                return self._finish_external()
            if selected == old and selected not in available:
                return self._finish_external()
            if selected in available:
                entry_id,learner_id = json.loads(selected)
                self._phase6_config = {'entry_id':entry_id,'learner_id':learner_id,'subjects':{}}
                if current.get('learner_id') == learner_id:
                    self._phase6_config['subjects'] = dict(current.get('subjects',{}))
                self._phase6_books = [b for b in available[selected].get('collections',[]) if valid_id(b.get('collection_id')) and valid_id(b.get('owner_id'))]
                self._phase6_index = 0
                return await self.async_step_phase6_subject()
            errors['base'] = 'invalid_phase6_source'
        return self.async_show_form(step_id='phase6_profile',data_schema=vol.Schema({_optional('source',old):_choice(options)}),errors=errors)

    async def async_step_phase6_subject(self,user_input=None):
        index = self._phase6_index
        if index >= len(self._phase6_books):
            previous = self._external_child.get('phase6',{})
            if any(previous.get(k) != self._phase6_config[k] for k in ('entry_id','learner_id')):
                if options(self._external_child)['mode']!='combined':
                    self._external_child.pop('screen_time',None)
            self._external_child['phase6'] = self._phase6_config
            return self._finish_external()
        book = self._phase6_books[index]
        key = collection_key(book['collection_id'],book['owner_id'])
        errors = {}
        if user_input is not None:
            subject = user_input.get('subject','').strip()
            if len(subject) <= 80:
                self._phase6_config['subjects'][key] = subject
                self._phase6_index += 1
                return await self.async_step_phase6_subject()
            errors['base'] = 'invalid_subject'
        return self.async_show_form(step_id='phase6_subject',data_schema=vol.Schema({_optional('subject',self._phase6_config['subjects'].get(key,'')):str}),
                                    description_placeholders={'collection':book['name']},errors=errors)

    async def async_step_screen_time(self,user_input=None):
        if not self._data['children']:
            return self.async_abort(reason='no_children')
        if self._select_external_child(user_input):
            return await self.async_step_screen_time_limits()
        return self.async_show_form(step_id='screen_time',data_schema=self._child_choice())

    async def async_step_screen_time_limits(self,user_input=None):
        profile = self._external_child
        old = profile.get('screen_time',{})
        errors = {}
        if user_input is not None:
            config = {'enabled':user_input.get('enabled',False),
                      'targets':{d:user_input.get('target_'+d) or '' for d in DAYS},
                      'bases':{d:user_input.get('base_'+d,0) for d in DAYS},
                      'minimum':user_input.get('minimum',0),'maximum':user_input.get('maximum',1440),
                      'confirm_minutes':user_input.get('confirm_minutes',False)}
            try:
                if set(user_input)=={'enabled'} and user_input['enabled'] is False:
                    config = {'enabled':False}
                profile['screen_time'] = configured_screen(profile,config,self._data['children'],self.hass.states)
            except ValueError:
                errors['base'] = 'invalid_screen_time'
                old = config
            else:
                return self._finish_external()
        schema = {_optional('enabled',old.get('enabled',False)):bool,
                  _optional('confirm_minutes',old.get('confirm_minutes',confirmed_minutes(old))):bool,
                  _optional('minimum',old.get('minimum',0)):vol.All(vol.Coerce(int),vol.Range(min=0,max=1440)),
                  _optional('maximum',old.get('maximum',1440)):vol.All(vol.Coerce(int),vol.Range(min=0,max=1440))}
        for d in DAYS:
            existing = old.get('targets',{}).get(d)
            field = _optional('target_'+d,existing) if existing else vol.Optional('target_'+d)
            schema[field] = selector.EntitySelector(selector.EntitySelectorConfig(domain='number'))
            schema[_optional('base_'+d,old.get('bases',{}).get(d,0))] = vol.All(vol.Coerce(int),vol.Range(min=0,max=1440))
        return self.async_show_form(step_id='screen_time_limits',data_schema=vol.Schema(schema),errors=errors)

    async def async_step_panel_access(self,user_input=None):
        if not self._data['children']:
            return self.async_abort(reason='no_children')
        if self._select_external_child(user_input):
            return await self.async_step_panel_user()
        return self.async_show_form(step_id='panel_access',data_schema=self._child_choice())

    async def async_step_panel_user(self,user_input=None):
        profile = self._external_child
        errors = {}
        if user_input is not None:
            ident = user_input.get('user_id','').strip().lower()
            valid = not ident
            if re.fullmatch(r'[a-f0-9]{32}',ident):
                user = await self.hass.auth.async_get_user(ident)
                valid = bool(user and user.is_active and not user.is_admin
                             and ident not in self._data.get('guardian_users',[])
                             and not any(p['id']!=profile['id'] and p.get('panel_user')==ident for p in self._data['children']))
            if valid:
                profile['panel_user'] = ident
                return self._finish_external()
            errors['base'] = 'invalid_panel_user'
        return self.async_show_form(step_id='panel_user',data_schema=vol.Schema({_optional('user_id',profile.get('panel_user','')):str}),errors=errors)


    async def async_step_guardians(self,user_input=None):
        """Only native, administrator-owned options can grant guardian access."""
        errors={}
        old=self._data.get('guardian_users',[])
        if user_input is not None:
            raw=user_input.get('user_ids','')
            ids=list(dict.fromkeys(i.strip().lower() for i in re.split(r'[,\n]',raw) if i.strip())) if isinstance(raw,str) and len(raw)<=4096 else []
            valid=isinstance(raw,str) and len(raw)<=4096 and len(ids)<=30 and all(re.fullmatch(r'[a-f0-9]{32}',ident) for ident in ids)
            manager=getattr(self.config_entry,'runtime_data',None)
            if valid and manager is not None:
                from .access import child_user_ids
                valid=not (set(ids)&child_user_ids(manager))
            if valid:
                for ident in ids:
                    user=await self.hass.auth.async_get_user(ident)
                    if not user or not user.is_active or user.is_admin or getattr(user,'system_generated',False):
                        valid=False
                        break
            if valid and not any(p.get('panel_user') in ids or p.get('feedback_user') in ids for p in self._data['children']):
                self._data['guardian_users']=ids
                return self._finish_external()
            errors['base']='invalid_guardians'
            old=ids
        return self.async_show_form(step_id='guardians',data_schema=vol.Schema({
            _optional('user_ids',', '.join(old)):str}),errors=errors)
